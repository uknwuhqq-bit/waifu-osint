PROJECT_STRUCTURE = """
osint-oss/
├── main.py
├── requirements.txt
├── collectors/
│   ├── __init__.py
│   ├── base.py
│   ├── github_collector.py
│   ├── gitlab_collector.py
│   ├── gitee_collector.py
│   ├── sourceforge_collector.py
│   ├── pypi_collector.py
│   └── npm_collector.py
├── core/
│   ├── __init__.py
│   ├── models.py
│   ├── database.py
│   └── export.py
"""
REQUIREMENTS = "requests>=2.31.0"
from dataclasses import dataclass, asdict
from datetime import datetime

@dataclass
class Project:
    name: str            # nom du projet/dépôt
    description: str     # description
    url: str             # URL principale
    source: str          # plateforme d'origine (github, gitlab...)
    language: str        # langage principal
    stars: int           # popularité (étoiles/téléchargements)
    license_name: str    # licence détectée
    topics: list         # mots-clés/tags
    created_at: str      # date de création
    updated_at: str      # dernière mise à jour

    def to_dict(self):
        d = asdict(self)
        d["topics"] = ",".join(self.topics or [])
        return d

    @staticmethod
    def schema():
        return ["name", "description", "url", "source", "language",
                "stars", "license_name", "topics", "created_at", "updated_at"]
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "osint.db")

def get_conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT, description TEXT, url TEXT UNIQUE, source TEXT,
            language TEXT, stars INTEGER, license_name TEXT,
            topics TEXT, created_at TEXT, updated_at TEXT,
            first_seen TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    return conn

def save_projects(projects):
    """Insère en ignorant les doublons d'URL."""
    conn = get_conn()
    cur = conn.cursor()
    added = 0
    for p in projects:
        try:
            cur.execute(
                "INSERT OR IGNORE INTO projects "
                "(name, description, url, source, language, stars, "
                " license_name, topics, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (p.name, p.description, p.url, p.source, p.language,
                 p.stars, p.license_name, ",".join(p.topics or []),
                 p.created_at, p.updated_at))
            if cur.rowcount:
                added += 1
        except sqlite3.Error as e:
            print(f"[db] erreur sur {p.url}: {e}")
    conn.commit()
    conn.close()
    return added

def search(keyword):
    """Recherche par mot-clé dans nom, description et topics."""
    conn = get_conn()
    cur = conn.cursor()
    like = f"%{keyword.lower()}%"
    cur.execute("""
        SELECT name, url, source, language, stars, license_name, description
        FROM projects
        WHERE LOWER(name) LIKE ? OR LOWER(description) LIKE ? OR LOWER(topics) LIKE ?
        ORDER BY stars DESC
    """, (like, like, like))
    rows = cur.fetchall()
    conn.close()
    return rows

def stats():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT source, COUNT(*) FROM projects GROUP BY source")
    res = cur.fetchall()
    cur.execute("SELECT COUNT(*) FROM projects")
    total = cur.fetchone()[0]
    conn.close()
    return total, res
import json
import csv
import os
from core.database import get_conn

def export_json(path):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT name, description, url, source, language, stars, "
                "license_name, topics, created_at, updated_at FROM projects")
    cols = [d[0] for d in cur.description]
    data = [dict(zip(cols, r)) for r in cur.fetchall()]
    conn.close()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"[export] {len(data)} projets -> {path}")

def export_csv(path):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT name, description, url, source, language, stars, "
                "license_name, topics, created_at, updated_at FROM projects")
    rows = cur.fetchall()
    cols = [d[0] for d in cur.description]
    conn.close()
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)
    print(f"[export] {len(rows)} projets -> {path}")
import time
import requests

class BaseCollector:
    """Classe mère : session HTTP + respect des limites de débit."""
    name = "base"

    def __init__(self, token=None):
        self.s = requests.Session()
        if token:
            self.s.headers["Authorization"] = f"Bearer {token}"
        self.s.headers["User-Agent"] = "OSS-OSINT/1.0"

    def request(self, url, params=None, retries=3):
        """GET avec retry et gestion du rate-limit (en-tête Retry-After)."""
        for attempt in range(retries):
            try:
                r = self.s.get(url, params=params, timeout=30)
                if r.status_code == 403 and "Retry-After" in r.headers:
                    time.sleep(int(r.headers["Retry-After"]) + 1)
                    continue
                if r.status_code == 429:
                    time.sleep(60)
                    continue
                r.raise_for_status()
                return r.json()
            except requests.RequestException as e:
                print(f"[{self.name}] tentative {attempt+1}: {e}")
                time.sleep(5)
        return None

    def collect(self, query, limit):
        raise NotImplementedError
from collectors.base import BaseCollector
from core.models import Project

class GitHubCollector(BaseCollector):
    name = "github"

    def collect(self, query, limit):
        projects, page = [], 1
        while len(projects) < limit:
            data = self.request(
                "https://api.github.com/search/repositories",
                params={"q": query, "sort": "stars", "per_page": 100, "page": page})
            if not data or not data.get("items"):
                break
            for it in data["items"]:
                projects.append(Project(
                    name=it["full_name"],
                    description=it.get("description") or "",
                    url=it["html_url"],
                    source="github",
                    language=it.get("language") or "",
                    stars=it.get("stargazers_count", 0),
                    license_name=(it.get("license") or {}).get("spdx_id", ""),
                    topics=it.get("topics", []),
                    created_at=(it.get("created_at") or "")[:10],
                    updated_at=(it.get("pushed_at") or "")[:10]))
                if len(projects) >= limit:
                    break
            page += 1
        return projects
from collectors.base import BaseCollector
from core.models import Project

class GitLabCollector(BaseCollector):
    name = "gitlab"

    def collect(self, query, limit):
        projects, page = [], 1
        while len(projects) < limit:
            data = self.request(
                "https://gitlab.com/api/v4/projects",
                params={"search": query, "order_by": "last_activity_at",
                        "per_page": 100, "page": page,
                        "simple": "true"})
            if not data:
                break
            if isinstance(data, dict):
                break
            for it in data:
                projects.append(Project(
                    name=it["path_with_namespace"],
                    description=it.get("description") or "",
                    url=it["web_url"],
                    source="gitlab",
                    language="",
                    stars=it.get("star_count", 0),
                    license_name="",
                    topics=[],
                    created_at=(it.get("created_at") or "")[:10],
                    updated_at=(it.get("last_activity_at") or "")[:10]))
                if len(projects) >= limit:
                    break
            page += 1
        return projects
from collectors.base import BaseCollector
from core.models import Project

class GiteeCollector(BaseCollector):
    name = "gitee"

    def collect(self, query, limit):
        projects, page = [], 1
        while len(projects) < limit:
            data = self.request(
                "https://gitee.com/api/v5/search/repositories",
                params={"q": query, "per_page": 100, "page": page})
            if not data:
                break
            for it in data:
                projects.append(Project(
                    name=it["full_name"],
                    description=it.get("description") or "",
                    url=it["html_url"],
                    source="gitee",
                    language=it.get("language") or "",
                    stars=it.get("stargazers_count", 0),
                    license_name=it.get("license", "") or "",
                    topics=it.get("topic", "").split(","),
                    created_at=(it.get("created_at") or "")[:10],
                    updated_at=(it.get("updated_at") or "")[:10]))
                if len(projects) >= limit:
                    break
            page += 1
        return projects
import xml.etree.ElementTree as ET
from collectors.base import BaseCollector
from core.models import Project

class SourceForgeCollector(BaseCollector):
    name = "sourceforge"

    def collect(self, query, limit):
        projects, page = 1, []
        while len(projects) < limit:
            data = self.request(
                "https://sourceforge.net/rest/p",
                params={"q": query, "page": page, "limit": 100})
            if not data:
                break
            for it in data:
                projects.append(Project(
                    name=it.get("name", ""),
                    description=it.get("summary", {}).get("summary", "") if isinstance(it.get("summary"), dict) else "",
                    url=it.get("url", ""),
                    source="sourceforge",
                    language="",
                    stars=it.get("download_count", 0) or 0,
                    license_name="",
                    topics=[t.get("name") for t in (it.get("categories") or []) if isinstance(t, dict)],
                    created_at=it.get("created", "")[:10],
                    updated_at=it.get("updated", "")[:10]))
                if len(projects) >= limit:
                    break
            page += 1
        return projects
from collectors.base import BaseCollector
from core.models import Project
import xmlrpc.client

class PyPICollector(BaseCollector):
    name = "pypi"

    def collect(self, query, limit):
        projects = []
        # Liste complète via XMLRPC, filtrage local par mot-clé
        client = xmlrpc.client.Server("https://pypi.org/pypi")
        names = client.list_packages()  # peut être long : tout PyPI
        q = query.lower()
        # on échantillonne pour rester raisonnable si pas de requête ciblée
        for name in names:
            if q and q not in name.lower():
                continue
            data = self.request(f"https://pypi.org/pypi/{name}/json")
            if not data:
                continue
            info = data.get("info", {})
            projects.append(Project(
                name=name,
                description=info.get("summary", "") or "",
                url=f"https://pypi.org/project/{name}/",
                source="pypi",
                language="python",
                stars=0,
                license_name=info.get("license_expression", "") or "",
                topics=[c.split(" :: ")[-1] for c in (info.get("classifiers") or [])
                        if c.startswith("Topic ::")],
                created_at="", updated_at=""))
            if len(projects) >= limit:
                break
        return projects
import json
from collectors.base import BaseCollector
from core.models import Project

class NpmCollector(BaseCollector):
    name = "npm"

    def collect(self, query, limit):
        projects, offset = [], 0
        while len(projects) < limit:
            data = self.request(
                "https://registry.npmjs.org/-/v1/search",
                params={"text": query, "size": 250, "from": offset})
            if not data or not data.get("objects"):
                break
            for obj in data["objects"]:
                p = obj["package"]
                projects.append(Project(
                    name=p["name"],
                    description=p.get("description", "") or "",
                    url=p.get("links", {}).get("npm", ""),
                    source="npm",
                    language="javascript",
                    stars=0,
                    license_name=p.get("license", "") or "",
                    topics=[k for k in p.get("keywords", []) or []],
                    created_at=(p.get("date", {}) or {}).get("created", "")[:10],
                    updated_at=(p.get("date", {}) or {}).get("modified", "")[:10]))
                if len(projects) >= limit:
                    break
            offset += 250
        return projects
from collectors.github_collector import GitHubCollector
from collectors.gitlab_collector import GitLabCollector
from collectors.gitee_collector import GiteeCollector
from collectors.sourceforge_collector import SourceForgeCollector
from collectors.pypi_collector import PyPICollector
from collectors.npm_collector import NpmCollector

ALL_COLLECTORS = {
    "github": GitHubCollector,
    "gitlab": GitLabCollector,
    "gitee": GiteeCollector,
    "sourceforge": SourceForgeCollector,
    "pypi": PyPICollector,
    "npm": NpmCollector,
}
#!/usr/bin/env python3
"""OSINT OSS : recense les projets open source publics."""
import argparse
import sys
from collectors import ALL_COLLECTORS
from core.database import save_projects, search, stats
from core.export import export_json, export_csv

def cmd_collect(args):
    sources = ALL_COLLECTORS if args.all else {k: v for k, v in
              ALL_COLLECTORS.items() if k in args.sources.split(",")}
    if not sources:
        print("Source inconnue. Sources disponibles : " + ", ".join(ALL_COLLECTORS))
        sys.exit(1)
    token = args.token or None
    total = 0
    for name, cls in sources.items():
        print(f"\n[{name}] collecte de {args.limit} projets pour '{args.query}'...")
        try:
            collector = cls(token=token if name == "github" else None)
            projects = collector.collect(args.query, args.limit)
            added = save_projects(projects)
            total += added
            print(f"[{name}] {len(projects)} collectés, {added} nouveaux en base.")
        except Exception as e:
            print(f"[{name}] échec : {e}")
    print(f"\nTotal ajouté : {total}")

def cmd_search(args):
    rows = search(args.keyword)
    if not rows:
        print("Aucun résultat. Lance d'abord une collecte.")
        return
    print(f"{len(rows)} résultats :\n")
    for name, url, source, lang, stars, lic, desc in rows[:args.top]:
        print(f"{name} ({source}, {lang}, ★{stars}, {lic})\n  {url}\n  {desc[:120]}\n")

def cmd_stats(_):
    total, per_source = stats()
    print(f"Base : {total} projets au total")
    for s, n in per_source:
        print(f"  {s}: {n}")

def cmd_export(args):
    if args.format == "json":
        export_json(args.output)
    else:
        export_csv(args.output)

def main():
    p = argparse.ArgumentParser(description="OSINT des projets open source publics")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("collect", help="Collecter depuis les sources")
    c.add_argument("query", help="mot-clé de recherche (ex: 'security', 'osint')")
    c.add_argument("--limit", type=int, default=200, help="max par source")
    c.add_argument("--sources", default="github,gitlab,gitee,sourceforge,npm",
                   help="sources séparées par virgule")
    c.add_argument("--all", action="store_true", help="toutes les sources")
    c.add_argument("--token", default=None, help="token GitHub (évite le rate-limit)")
    c.set_defaults(func=cmd_collect)

    s = sub.add_parser("search", help="Rechercher dans la base locale")
    s.add_argument("keyword")
    s.add_argument("--top", type=int, default=20)
    s.set_defaults(func=cmd_search)

    st = sub.add_parser("stats", help="Statistiques de la base")
    st.set_defaults(func=cmd_stats)

    e = sub.add_parser("export", help="Exporter la base")
    e.add_argument("--format", choices=["json", "csv"], default="json")
    e.add_argument("--output", default="export.json")
    e.set_defaults(func=cmd_export)

    args = p.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()