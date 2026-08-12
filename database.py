import sqlite3
import sqlite3
import os
DB_PATH = "media_lib.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS asset (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        file_path TEXT NOT NULL,
        file_type TEXT,
        sharpness REAL,
        tags TEXT,
        phash TEXT,
        created_at TEXT
    )""")
    conn.commit()
    conn.close()

def add_asset(file_path, file_type, sharpness, tags="", phash=""):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        INSERT INTO asset (file_path, file_type, sharpness, tags, phash, created_at)
        VALUES (?, ?, ?, ?, ?, datetime('now'))
    """, (file_path, file_type, sharpness, tags, phash))
    conn.commit()
    conn.close()

def get_all_assets():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, file_path, file_type, sharpness, tags FROM asset ORDER BY id DESC")
    rows = c.fetchall()
    conn.close()
    return rows

def get_all_phashes():
    """返回库里所有图片的 (id, phash),用于去重比对"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, phash FROM asset WHERE phash IS NOT NULL AND phash != ''")
    rows = c.fetchall()
    conn.close()
    return rows

def get_assets_by_min_score(min_score):
    """返回评分达标的图片路径列表,用于批量导出"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT file_path FROM asset WHERE sharpness >= ?", (min_score,))
    rows = [r[0] for r in c.fetchall()]
    conn.close()
    return rows

def remove_missing_assets():
    """删掉那些文件已经不存在的数据库记录,返回删了几条"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, file_path FROM asset")
    rows = c.fetchall()
    removed = 0
    for _id, p in rows:
        if not os.path.exists(p):
            c.execute("DELETE FROM asset WHERE id = ?", (_id,))
            removed += 1
    conn.commit()
    conn.close()
    return removed

def clear_all_assets():
    """清空素材库所有记录(不删硬盘上的图片文件),返回删了几条"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM asset")
    n = c.fetchone()[0]
    c.execute("DELETE FROM asset")
    conn.commit()
    conn.close()
    return n