"""
Ingestion : charge les fichiers sources bruts dans le schéma `raw` de Postgres.

Principes :
- Les données sont chargées TELLES QUELLES, toutes les colonnes en texte.
  Le nettoyage et le typage se font ensuite dans dbt (staging).
- Le script est idempotent : chaque table est supprimée puis recréée,
  on peut le relancer autant de fois qu'on veut sans créer de doublons.
- Chaque ligne DVF garde la trace de son fichier d'origine (_source_file).

Usage (depuis la racine du projet, venv activé, Docker lancé) :
    python ingestion/load_raw.py
"""

import json
import re
import time
import unicodedata
from pathlib import Path

import psycopg2
import requests
from psycopg2.extras import execute_values

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"
DB = dict(host="localhost", port=5432, user="immo", password="immo", dbname="immo")

INSEE_FILE = "DS_FILOSOFI_CC_2023_data.csv"
GEO_API = "https://geo.api.gouv.fr/communes"
GEO_FIELDS = "nom,code,codeDepartement,codeRegion,population"


def snake_case(name: str) -> str:
    """'Valeur fonciere' -> 'valeur_fonciere', 'Surface Carrez du 1er lot' -> 'surface_carrez_du_1er_lot'."""
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def read_header(path: Path, sep: str) -> list[str]:
    with open(path, encoding="utf-8-sig") as f:
        header = f.readline().rstrip("\r\n").split(sep)
    cols = [snake_case(h.strip('"')) for h in header]
    if len(cols) != len(set(cols)):
        raise ValueError(f"Noms de colonnes en double après normalisation : {path.name}")
    return cols


def recreate_table(cur, table: str, columns: list[str]) -> None:
    cur.execute(f"drop table if exists raw.{table}")
    cols_sql = ", ".join(f'"{c}" text' for c in columns)
    cur.execute(f"create table raw.{table} ({cols_sql})")


def copy_file(cur, table: str, columns: list[str], path: Path, sep: str, quote: str) -> None:
    """COPY rapide d'un fichier délimité dans une table (en-tête ignoré)."""
    cols_sql = ", ".join(f'"{c}"' for c in columns)
    sql = (
        f"copy raw.{table} ({cols_sql}) from stdin "
        f"with (format csv, delimiter '{sep}', quote {quote})"
    )
    with open(path, encoding="utf-8-sig") as f:
        f.readline()  # saute l'en-tête
        cur.copy_expert(sql, f)


def count(cur, table: str) -> int:
    cur.execute(f"select count(*) from raw.{table}")
    return cur.fetchone()[0]


# --------------------------------------------------------------------------- #
# DVF
# --------------------------------------------------------------------------- #
def load_dvf(cur) -> None:
    files = sorted(p for p in DATA_DIR.glob("*.txt")
               if p.name.lower().startswith("valeursfoncieres-"))
    if not files:
        raise FileNotFoundError(f"Aucun fichier valeursfoncieres-*.txt dans {DATA_DIR}")

    columns = read_header(files[0], "|")
    recreate_table(cur, "dvf", columns + ["_source_file"])

    for path in files:
        if read_header(path, "|") != columns:
            raise ValueError(f"{path.name} n'a pas les mêmes colonnes que {files[0].name}")
        # Astuce : la valeur par défaut remplit _source_file pendant le COPY
        cur.execute(
            "alter table raw.dvf alter column _source_file set default %s", (path.name,)
        )
        t0 = time.time()
        # DVF n'utilise pas de guillemets : on désactive le quoting (caractère \x01)
        # pour qu'un " isolé dans un champ ne casse pas le chargement.
        copy_file(cur, "dvf", columns, path, sep="|", quote=r"E'\x01'")
        print(f"  {path.name} chargé en {time.time() - t0:.0f}s")

    cur.execute("alter table raw.dvf alter column _source_file drop default")
    print(f"raw.dvf : {count(cur, 'dvf'):,} lignes")


# --------------------------------------------------------------------------- #
# INSEE Filosofi
# --------------------------------------------------------------------------- #
def load_insee(cur) -> None:
    path = DATA_DIR / INSEE_FILE
    columns = read_header(path, ";")
    recreate_table(cur, "insee_filosofi", columns)
    copy_file(cur, "insee_filosofi", columns, path, sep=";", quote="'\"'")
    print(f"raw.insee_filosofi : {count(cur, 'insee_filosofi'):,} lignes")


# --------------------------------------------------------------------------- #
# Référentiel communes (API Géo) : communes + arrondissements municipaux
# --------------------------------------------------------------------------- #
def fetch_geo(type_: str) -> list[dict]:
    resp = requests.get(GEO_API, params={"fields": GEO_FIELDS, "type": type_}, timeout=60)
    resp.raise_for_status()
    rows = resp.json()
    for r in rows:
        r["type"] = type_
    return rows


def load_communes(cur) -> None:
    rows = fetch_geo("commune-actuelle") + fetch_geo("arrondissement-municipal")

    # Trace du snapshot téléchargé (l'API évolue dans le temps)
    snapshot = DATA_DIR / "communes_api_snapshot.json"
    snapshot.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")

    columns = ["code", "nom", "code_departement", "code_region", "population", "type"]
    recreate_table(cur, "communes", columns)
    values = [
        (
            r.get("code"),
            r.get("nom"),
            r.get("codeDepartement"),
            r.get("codeRegion"),
            None if r.get("population") is None else str(r["population"]),
            r["type"],
        )
        for r in rows
    ]
    execute_values(cur, f"insert into raw.communes ({', '.join(columns)}) values %s", values)
    print(f"raw.communes : {count(cur, 'communes'):,} lignes (dont arrondissements)")


# --------------------------------------------------------------------------- #
def main() -> None:
    with psycopg2.connect(**DB) as conn:
        with conn.cursor() as cur:
            cur.execute("create schema if not exists raw")
            print("Chargement DVF…")
            load_dvf(cur)
            print("Chargement INSEE…")
            load_insee(cur)
            print("Chargement communes (API Géo)…")
            load_communes(cur)
    # `with psycopg2.connect` valide la transaction à la sortie : tout ou rien.
    print("Ingestion terminée ✅")


if __name__ == "__main__":
    main()