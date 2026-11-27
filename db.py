from typing import Optional, List, Dict
from sqlalchemy import create_engine, text
from pydantic_settings import BaseSettings, SettingsConfigDict
import pandas as pd
import logging

log = logging.getLogger(__name__)

class DBSettings(BaseSettings):
    database_url: str
    student_name: str

    model_config = SettingsConfigDict(
        env_file=".env", case_sensitive=False, extra="ignore"
    )

settings = DBSettings()
engine = create_engine(settings.database_url)

SCHEMA = "ai_engineer3"
ARTICLES_TABLE = f'"{SCHEMA}".articles_{settings.student_name}'
ATTRITION_TABLE_NAME = f"raw_attrition_{settings.student_name}"
ATTRITION_TABLE = f'"{SCHEMA}".{ATTRITION_TABLE_NAME}'

def init_db():
    """Create tables and indexes if they don't exist."""
    ddl = f"""
    CREATE SCHEMA IF NOT EXISTS {SCHEMA};
    CREATE TABLE IF NOT EXISTS {ARTICLES_TABLE} (
        id           SERIAL PRIMARY KEY,
        title        TEXT NOT NULL,
        url          TEXT UNIQUE NOT NULL,
        source       TEXT NOT NULL,
        content      TEXT,
        published_at TIMESTAMP,
        scraped_at   TIMESTAMP DEFAULT NOW()
    );
    CREATE INDEX IF NOT EXISTS idx_articles_source
        ON {ARTICLES_TABLE}(source);
    CREATE INDEX IF NOT EXISTS idx_articles_published
        ON {ARTICLES_TABLE}(published_at DESC);
    """
    with engine.begin() as conn:
        conn.execute(text(ddl))
    log.info("Database ready. Table: %s", ARTICLES_TABLE)

def save_articles(df: pd.DataFrame) -> int:
    """Insert articles with ON CONFLICT — safe to re-run."""
    if df.empty:
        log.warning("DataFrame kosong, tidak ada yang di-insert.")
        return 0

    inserted = 0
    with engine.begin() as conn:
        for _, row in df.iterrows():
            result = conn.execute(
                text(f"""
                    INSERT INTO {ARTICLES_TABLE}
                        (title, url, source, content, published_at)
                    VALUES
                        (:title, :url, :source, :content, :published_at)
                    ON CONFLICT (url) DO NOTHING
                """),
                {
                    "title": row["title"],
                    "url": row["url"],
                    "source": row["source"],
                    "content": row["content"],
                    "published_at": row["published_at"]
                    if pd.notna(row["published_at"])
                    else None,
                },
            )
            inserted += result.rowcount

    log.info("Insert selesai: %d baru dari %d record.", inserted, len(df))
    return inserted


def count_articles() -> int:
    """Count total articles in DB."""
    with engine.connect() as conn:
        result = conn.execute(text(f"SELECT COUNT(*) FROM {ARTICLES_TABLE}"))
        return result.scalar()

def count_articles_by_source() -> Dict[str, int]:
    """
    Hitung jumlah artikel per source.
    Return contoh: {"bbc": 50, "nytimes": 30, "books.toscrape": 200}
    """
    query = text(f"""
        SELECT source, COUNT(*) AS article_count
        FROM {ARTICLES_TABLE}
        GROUP BY source
        ORDER BY source
    """)
    with engine.connect() as conn:
        rows = conn.execute(query).mappings().all()
    return {row["source"]: int(row["article_count"]) for row in rows}

def get_articles(
    source: Optional[str] = None,
    title: Optional[str] = None,
    limit: int = 20,
) -> List[Dict]:
    """
    Cari articles dengan optional filter source dan title.

    Contoh pemanggilan:
      get_articles(source="bbc", limit=5)           → artikel BBC saja
      get_articles(title="python", limit=10)         → judul mengandung "python"
      get_articles(source="bbc", title="AI", limit=5) → BBC + judul ada "AI"
    """
    query = f"SELECT * FROM {ARTICLES_TABLE} WHERE 1=1"
    params = {"limit": limit}
    if source:
        query += " AND source = :source"
        params["source"] = source
    if title:
        query += " AND title ILIKE :title"
        params["title"] = f"%{title}%"
    query += " ORDER BY published_at DESC NULLS LAST LIMIT :limit"
    with engine.connect() as conn:
        rows = conn.execute(text(query), params).mappings().all()
    return [dict(row) for row in rows]


def get_article_by_id(article_id: int) -> Optional[Dict]:
    """Get single article by ID. Return None jika tidak ditemukan."""
    with engine.connect() as conn:
        row = conn.execute(
            text(f"SELECT * FROM {ARTICLES_TABLE} WHERE id = :id"),
            {"id": article_id},
        ).mappings().first()
    return dict(row) if row else None

def get_attrition_summary() -> Dict:
    """
    Overall stats: total karyawan, jumlah & rate attrition.
    Return contoh: {"total_employees": 1470, "attrition_yes": 237, ...}
    """
    query = text(f"""
        SELECT COUNT(*) AS total_employees,
               COUNT(*) FILTER (WHERE "Attrition" = 'Yes') AS attrition_yes,
               COUNT(*) FILTER (WHERE "Attrition" = 'No') AS attrition_no
        FROM {ATTRITION_TABLE}
    """)
    with engine.connect() as conn:
        row = conn.execute(query).mappings().one()
    total = int(row["total_employees"] or 0)
    yes = int(row["attrition_yes"] or 0)
    no = int(row["attrition_no"] or 0)
    return {"total_employees": total, "attrition_yes": yes,
            "attrition_no": no, "attrition_rate": round(yes / total, 4) if total else 0.0}


def get_attrition_by_department() -> List[Dict]:
    """
    Attrition rate + avg income per department.
    Ini gabungan query 1 & 2 dari transform_attrition.sql Session 9.
    """
    query = text(f"""
        SELECT "Department",
               COUNT(*) AS total,
               COUNT(*) FILTER (WHERE "Attrition" = 'Yes') AS attrition_count,
               COUNT(*) FILTER (WHERE "Attrition" = 'Yes')::float / NULLIF(COUNT(*), 0) AS attrition_rate,
               AVG("MonthlyIncome") AS avg_income
        FROM {ATTRITION_TABLE}
        GROUP BY "Department"
        ORDER BY "Department"
    """)
    with engine.connect() as conn:
        rows = conn.execute(query).mappings().all()
    return [dict(row) for row in rows]


def get_attrition_by_tenure() -> List[Dict]:
    """
    Attrition by tenure bucket.
    Ini query 3 dari transform_attrition.sql Session 9.
    """
    query = text(f"""
        SELECT CASE
                 WHEN "YearsAtCompany" < 2 THEN 'new (<2y)'
                 WHEN "YearsAtCompany" < 5 THEN 'mid (2-5y)'
                 ELSE 'veteran (5y+)'
               END AS tenure_bucket,
               COUNT(*) AS total,
               COUNT(*) FILTER (WHERE "Attrition" = 'Yes') AS attrition_count,
               COUNT(*) FILTER (WHERE "Attrition" = 'Yes')::float / NULLIF(COUNT(*), 0) AS attrition_rate
        FROM {ATTRITION_TABLE}
        GROUP BY tenure_bucket
        ORDER BY tenure_bucket
    """)
    with engine.connect() as conn:
        return [dict(row) for row in conn.execute(query).mappings().all()]


def get_attrition_by_overtime() -> List[Dict]:
    """
    Attrition by overtime status.
    Ini query 4 dari transform_attrition.sql Session 9.
    """
    query = text(f"""
        SELECT "OverTime", COUNT(*) AS total,
               COUNT(*) FILTER (WHERE "Attrition" = 'Yes') AS attrition_count,
               COUNT(*) FILTER (WHERE "Attrition" = 'Yes')::float / NULLIF(COUNT(*), 0) AS attrition_rate
        FROM {ATTRITION_TABLE}
        GROUP BY "OverTime"
        ORDER BY "OverTime"
    """)
    with engine.connect() as conn:
        return [dict(row) for row in conn.execute(query).mappings().all()]


def get_top_earners_by_department(limit_per_dept: int = 5) -> List[Dict]:
    """
    Top earners per department menggunakan RANK() window function.
    Ini query 5 dari transform_attrition.sql Session 9.
    """
    query = text(f"""
        SELECT "EmployeeNumber", "Department", "JobRole", "MonthlyIncome",
               "Attrition", income_rank
        FROM (
            SELECT "EmployeeNumber", "Department", "JobRole", "MonthlyIncome",
                   "Attrition",
                   RANK() OVER (PARTITION BY "Department" ORDER BY "MonthlyIncome" DESC) AS income_rank
            FROM {ATTRITION_TABLE}
        ) ranked
        WHERE income_rank <= :limit_per_dept
        ORDER BY "Department", income_rank, "EmployeeNumber"
    """)
    with engine.connect() as conn:
        return [dict(row) for row in conn.execute(query, {"limit_per_dept": limit_per_dept}).mappings().all()]


def search_articles(
    source: Optional[str] = None,
    title: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    page: int = 1,
    per_page: int = 10,
) -> Dict:
    """Search articles with filters and SQL pagination; returns rows and total count."""
    where = " WHERE 1=1"
    params = {"limit": per_page, "offset": (page - 1) * per_page}
    if source:
        where += " AND source = :source"
        params["source"] = source
    if title:
        where += " AND title ILIKE :title"
        params["title"] = f"%{title}%"
    if date_from:
        where += " AND published_at::date >= CAST(:date_from AS date)"
        params["date_from"] = date_from
    if date_to:
        where += " AND published_at::date <= CAST(:date_to AS date)"
        params["date_to"] = date_to
    with engine.connect() as conn:
        total = conn.execute(text(f"SELECT COUNT(*) FROM {ARTICLES_TABLE}{where}"), params).scalar_one()
        rows = conn.execute(text(f"""
            SELECT * FROM {ARTICLES_TABLE}{where}
            ORDER BY published_at DESC NULLS LAST, id DESC
            LIMIT :limit OFFSET :offset
        """), params).mappings().all()
    return {"data": [dict(row) for row in rows], "total_items": int(total)}


def get_department_detail(dept_name: str) -> Optional[Dict]:
    """Detailed attrition metrics and top three earners for one department."""
    query = text(f"""
        SELECT "Department" AS department,
               COUNT(*) AS total_employees,
               COUNT(*) FILTER (WHERE "Attrition" = 'Yes') AS attrition_count,
               COUNT(*) FILTER (WHERE "Attrition" = 'Yes')::float / NULLIF(COUNT(*), 0) AS attrition_rate,
               AVG("MonthlyIncome") AS avg_income,
               MIN("MonthlyIncome") AS min_income,
               MAX("MonthlyIncome") AS max_income
        FROM {ATTRITION_TABLE}
        WHERE LOWER("Department") = LOWER(:dept_name)
        GROUP BY "Department"
    """)
    top_query = text(f"""
        SELECT "EmployeeNumber", "JobRole", "MonthlyIncome"
        FROM (
            SELECT "EmployeeNumber", "JobRole", "MonthlyIncome",
                   RANK() OVER (ORDER BY "MonthlyIncome" DESC) AS income_rank
            FROM {ATTRITION_TABLE}
            WHERE LOWER("Department") = LOWER(:dept_name)
        ) ranked
        WHERE income_rank <= 3
        ORDER BY income_rank, "EmployeeNumber"
        LIMIT 3
    """)
    with engine.connect() as conn:
        row = conn.execute(query, {"dept_name": dept_name}).mappings().first()
        if not row:
            return None
        result = dict(row)
        result["attrition_rate"] = round(float(result["attrition_rate"] or 0), 4)
        result["avg_income"] = round(float(result["avg_income"] or 0), 2)
        result["top_earners"] = [dict(r) for r in conn.execute(top_query, {"dept_name": dept_name}).mappings().all()]
        return result


def get_attrition_risk_profile(limit: int = 20) -> List[Dict]:
    """Return employees satisfying all three high-risk conditions."""
    query = text(f"""
        WITH dept_avg AS (
            SELECT "Department", AVG("MonthlyIncome") AS avg_income
            FROM {ATTRITION_TABLE}
            GROUP BY "Department"
        )
        SELECT e.*
        FROM {ATTRITION_TABLE} e
        JOIN dept_avg d ON e."Department" = d."Department"
        WHERE e."OverTime" = 'Yes'
          AND e."YearsAtCompany" < 3
          AND e."MonthlyIncome" < d.avg_income
        ORDER BY e."YearsAtCompany", e."MonthlyIncome"
        LIMIT :limit
    """)
    with engine.connect() as conn:
        return [dict(row) for row in conn.execute(query, {"limit": limit}).mappings().all()]
