import json
import os
import sqlite3
import sys
from datetime import date, datetime, timedelta


def is_android() -> bool:
    return (
        sys.platform == "android"
        or "ANDROID_ROOT" in os.environ
        or "ANDROID_ARGUMENT" in os.environ
        or "ANDROID_DATA" in os.environ
    )


def get_db_path():
    if is_android():
        data_dir = os.environ.get("FLET_APP_STORAGE_DATA") or os.path.expanduser("~")
        os.makedirs(data_dir, exist_ok=True)
        return os.path.join(data_dir, "medications.db")
    if getattr(sys, "frozen", False):
        base_dir = os.path.dirname(sys.executable)
    else:
        main_path = os.path.abspath(sys.argv[0])
        main_dir = os.path.dirname(main_path)
        if os.path.basename(main_dir) == "src":
            base_dir = os.path.dirname(main_dir)
        else:
            base_dir = main_dir
    return os.path.join(base_dir, "medications.db")


DB_NAME = get_db_path()


def _now_ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _compute_daily_equivalent(
    dose_amount: float,
    schedule_times: str,
    frequency_type: str,
    frequency_value: str,
) -> float:
    """Compute average daily consumption from dose amount, times/day, and frequency."""
    times = [t.strip() for t in (schedule_times or "").split(",") if t.strip()]
    intakes_per_day = max(1, len(times))
    per_scheduled_day = max(0.0, float(dose_amount)) * intakes_per_day

    if frequency_type == "every_n_days":
        try:
            n = max(1, int(frequency_value or 1))
        except ValueError:
            n = 1
        return per_scheduled_day / n
    if frequency_type == "weekdays":
        days = [d.strip() for d in (frequency_value or "").split(",") if d.strip()]
        if not days:
            return 0.0
        return per_scheduled_day * (len(days) / 7.0)
    return per_scheduled_day


def create_tables():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()

    # 1. Patients table
    c.execute(
        """CREATE TABLE IF NOT EXISTS patients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            birth_date TEXT DEFAULT '',
            color_hex TEXT DEFAULT '#10b981',
            notes TEXT DEFAULT '',
            created_at TEXT,
            updated_at TEXT
        )"""
    )

    # 2. Conditions table
    c.execute(
        """CREATE TABLE IF NOT EXISTS conditions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            is_chronic INTEGER NOT NULL DEFAULT 1,
            start_date TEXT DEFAULT '',
            duration_days INTEGER,
            end_date TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Ενεργή',
            notes TEXT DEFAULT '',
            updated_at TEXT,
            FOREIGN KEY (patient_id) REFERENCES patients(id)
        )"""
    )

    # 3. Medications table
    c.execute(
        """CREATE TABLE IF NOT EXISTS medications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            type TEXT NOT NULL,
            pieces_per_box INTEGER NOT NULL,
            current_boxes INTEGER NOT NULL DEFAULT 0,
            current_pieces REAL NOT NULL DEFAULT 0,
            inventory_date TEXT,
            updated_at TEXT,
            patient_id INTEGER,
            condition_id INTEGER,
            is_active INTEGER NOT NULL DEFAULT 1
        )"""
    )

    c.execute("PRAGMA table_info(medications)")
    med_cols = [col[1] for col in c.fetchall()]
    if "inventory_date" not in med_cols:
        c.execute("ALTER TABLE medications ADD COLUMN inventory_date TEXT")
    if "updated_at" not in med_cols:
        c.execute("ALTER TABLE medications ADD COLUMN updated_at TEXT")
    if "patient_id" not in med_cols:
        c.execute("ALTER TABLE medications ADD COLUMN patient_id INTEGER")
    if "condition_id" not in med_cols:
        c.execute("ALTER TABLE medications ADD COLUMN condition_id INTEGER")
    if "is_active" not in med_cols:
        c.execute("ALTER TABLE medications ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")

    c.execute(
        """UPDATE medications
           SET updated_at = COALESCE(NULLIF(inventory_date, ''), '1970-01-01') || ' 00:00:00'
           WHERE updated_at IS NULL OR updated_at = ''"""
    )

    # Ensure at least one default patient exists & migrate orphan medications ONCE (v1 -> v2)
    c.execute("SELECT id FROM patients ORDER BY id ASC LIMIT 1")
    row = c.fetchone()
    if row is None:
        now = _now_ts()
        c.execute(
            """INSERT INTO patients (name, birth_date, color_hex, notes, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            ("Κύριος Ασθενής", "", "#10b981", "", now, now),
        )
        default_pid = c.lastrowid
    else:
        default_pid = row[0]

    # Settings table (created early so migration flags work)
    c.execute(
        """CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )"""
    )
    c.execute("SELECT value FROM settings WHERE key = 'migrated_v2_patients'")
    if c.fetchone() is None:
        c.execute("UPDATE medications SET patient_id = ? WHERE patient_id IS NULL", (default_pid,))
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('migrated_v2_patients', '1')")

    # 4. Dosages table
    c.execute(
        """CREATE TABLE IF NOT EXISTS dosages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            med_id INTEGER NOT NULL,
            dosage_per_day REAL NOT NULL DEFAULT 0,
            dose_amount REAL DEFAULT 1.0,
            schedule_times TEXT DEFAULT 'Πρωί',
            frequency_type TEXT DEFAULT 'daily',
            frequency_value TEXT DEFAULT '1',
            meal_relation TEXT DEFAULT 'Οποτεδήποτε',
            FOREIGN KEY (med_id) REFERENCES medications(id)
        )"""
    )

    c.execute("PRAGMA table_info(dosages)")
    dos_cols = [col[1] for col in c.fetchall()]
    migrations = [
        ("dose_amount", "REAL"),
        ("schedule_times", "TEXT DEFAULT 'Πρωί'"),
        ("frequency_type", "TEXT DEFAULT 'daily'"),
        ("frequency_value", "TEXT DEFAULT '1'"),
        ("meal_relation", "TEXT DEFAULT 'Οποτεδήποτε'"),
    ]
    for col_name, col_def in migrations:
        if col_name not in dos_cols:
            c.execute(f"ALTER TABLE dosages ADD COLUMN {col_name} {col_def}")

    c.execute(
        """UPDATE dosages
           SET dose_amount = COALESCE(dosage_per_day, 0),
               schedule_times = COALESCE(NULLIF(schedule_times, ''), 'Πρωί'),
               frequency_type = COALESCE(NULLIF(frequency_type, ''), 'daily'),
               frequency_value = COALESCE(NULLIF(frequency_value, ''), '1'),
               meal_relation = COALESCE(NULLIF(meal_relation, ''), 'Οποτεδήποτε')
           WHERE dose_amount IS NULL"""
    )

    # 5. Active Ingredients & Medication-Ingredients link
    c.execute(
        """CREATE TABLE IF NOT EXISTS active_ingredients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name_en TEXT NOT NULL UNIQUE,
            name_el TEXT DEFAULT '',
            atc_code TEXT DEFAULT '',
            rxcui TEXT DEFAULT '',
            drug_class TEXT DEFAULT ''
        )"""
    )

    c.execute(
        """CREATE TABLE IF NOT EXISTS medication_ingredients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            med_id INTEGER NOT NULL,
            ingredient_id INTEGER NOT NULL,
            strength TEXT DEFAULT '',
            unit TEXT DEFAULT 'mg',
            FOREIGN KEY (med_id) REFERENCES medications(id),
            FOREIGN KEY (ingredient_id) REFERENCES active_ingredients(id)
        )"""
    )

    # 6. Allergies table
    c.execute(
        """CREATE TABLE IF NOT EXISTS allergies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER NOT NULL,
            target_type TEXT NOT NULL DEFAULT 'substance',
            ingredient_id INTEGER,
            target_name TEXT NOT NULL,
            severity TEXT NOT NULL DEFAULT 'Μέτρια',
            reaction_notes TEXT DEFAULT '',
            diagnosed_date TEXT DEFAULT '',
            updated_at TEXT,
            FOREIGN KEY (patient_id) REFERENCES patients(id),
            FOREIGN KEY (ingredient_id) REFERENCES active_ingredients(id)
        )"""
    )

    # 7. Online Drug Lookup Cache
    c.execute(
        """CREATE TABLE IF NOT EXISTS med_catalog_cache (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            brand_name TEXT NOT NULL UNIQUE,
            ingredients_json TEXT NOT NULL,
            drug_class TEXT DEFAULT '',
            source TEXT DEFAULT 'local',
            updated_at TEXT
        )"""
    )

    # 8. Settings table
    c.execute("SELECT value FROM settings WHERE key = 'migrated_zero_dose_stock'")
    if c.fetchone() is None:
        c.execute(
            """UPDATE medications
               SET patient_id = NULL, condition_id = NULL
               WHERE id IN (SELECT med_id FROM dosages WHERE COALESCE(dose_amount, dosage_per_day, 0) <= 0)"""
        )
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('migrated_zero_dose_stock', '1')")

    conn.commit()
    conn.close()
    refresh_condition_statuses()


def get_setting(key: str, default: str = "") -> str:
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = c.fetchone()
    conn.close()
    return row[0] if row and row[0] is not None else default


def set_setting(key: str, value: str):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()
    conn.close()


# ------------------------------------------------------------------
# Patients CRUD
# ------------------------------------------------------------------
def get_all_patients() -> list[dict]:
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        "SELECT id, name, birth_date, color_hex, notes, created_at, updated_at FROM patients ORDER BY id ASC"
    )
    rows = c.fetchall()
    conn.close()
    return [
        {
            "id": r[0],
            "name": r[1],
            "birth_date": r[2] or "",
            "color_hex": r[3] or "#10b981",
            "notes": r[4] or "",
            "created_at": r[5] or "",
            "updated_at": r[6] or "",
        }
        for r in rows
    ]


def get_patient(patient_id: int) -> dict | None:
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        "SELECT id, name, birth_date, color_hex, notes, created_at, updated_at FROM patients WHERE id = ?",
        (patient_id,),
    )
    r = c.fetchone()
    conn.close()
    if not r:
        return None
    return {
        "id": r[0],
        "name": r[1],
        "birth_date": r[2] or "",
        "color_hex": r[3] or "#10b981",
        "notes": r[4] or "",
        "created_at": r[5] or "",
        "updated_at": r[6] or "",
    }


def get_default_patient_id() -> int:
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT id FROM patients ORDER BY id ASC LIMIT 1")
    r = c.fetchone()
    conn.close()
    return r[0] if r else 1


def add_patient(name: str, birth_date: str = "", color_hex: str = "#10b981", notes: str = "") -> int:
    now = _now_ts()
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        """INSERT INTO patients (name, birth_date, color_hex, notes, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (name.strip(), birth_date.strip(), color_hex or "#10b981", notes.strip(), now, now),
    )
    pid = c.lastrowid
    conn.commit()
    conn.close()
    return pid


def update_patient(patient_id: int, name: str, birth_date: str = "", color_hex: str = "#10b981", notes: str = ""):
    now = _now_ts()
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        """UPDATE patients SET name = ?, birth_date = ?, color_hex = ?, notes = ?, updated_at = ?
           WHERE id = ?""",
        (name.strip(), birth_date.strip(), color_hex or "#10b981", notes.strip(), now, patient_id),
    )
    conn.commit()
    conn.close()


def delete_patient(patient_id: int) -> bool:
    """Delete a patient and their associated data, refusing if it is the last remaining patient."""
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM patients")
    count = c.fetchone()[0]
    if count <= 1:
        conn.close()
        return False
    c.execute("SELECT id FROM medications WHERE patient_id = ?", (patient_id,))
    med_ids = [r[0] for r in c.fetchall()]
    for mid in med_ids:
        c.execute("DELETE FROM dosages WHERE med_id = ?", (mid,))
        c.execute("DELETE FROM medication_ingredients WHERE med_id = ?", (mid,))
    c.execute("DELETE FROM medications WHERE patient_id = ?", (patient_id,))
    c.execute("DELETE FROM conditions WHERE patient_id = ?", (patient_id,))
    c.execute("DELETE FROM allergies WHERE patient_id = ?", (patient_id,))
    c.execute("DELETE FROM patients WHERE id = ?", (patient_id,))
    conn.commit()
    conn.close()
    return True


# ------------------------------------------------------------------
# Conditions CRUD
# ------------------------------------------------------------------
def refresh_condition_statuses():
    """Auto-transition expired finite conditions to 'Ολοκληρωμένη'."""
    today_s = _today_str()
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        """UPDATE conditions
           SET status = 'Ολοκληρωμένη'
           WHERE is_chronic = 0
             AND status = 'Ενεργή'
             AND end_date IS NOT NULL
             AND end_date != ''
             AND end_date < ?""",
        (today_s,),
    )
    conn.commit()
    conn.close()


def _compute_end_date(start_date_str: str, duration_days: int | None, end_date_str: str) -> str:
    if end_date_str and end_date_str.strip():
        return end_date_str.strip()
    if start_date_str and duration_days and duration_days > 0:
        try:
            sd = datetime.strptime(start_date_str.strip(), "%Y-%m-%d").date()
            ed = sd + timedelta(days=int(duration_days) - 1)
            return ed.strftime("%Y-%m-%d")
        except ValueError:
            pass
    return ""


def get_conditions(patient_id: int | None = None, active_only: bool = False) -> list[dict]:
    refresh_condition_statuses()
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    query = """SELECT id, patient_id, name, is_chronic, start_date, duration_days, end_date, status, notes, updated_at
               FROM conditions WHERE 1=1"""
    params = []
    if patient_id is not None:
        query += " AND patient_id = ?"
        params.append(patient_id)
    if active_only:
        query += " AND status = 'Ενεργή'"
    query += " ORDER BY is_chronic DESC, status ASC, start_date DESC, name COLLATE NOCASE ASC"
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    return [
        {
            "id": r[0],
            "patient_id": r[1],
            "name": r[2],
            "is_chronic": bool(r[3]),
            "start_date": r[4] or "",
            "duration_days": r[5],
            "end_date": r[6] or "",
            "status": r[7] or "Ενεργή",
            "notes": r[8] or "",
            "updated_at": r[9] or "",
        }
        for r in rows
    ]


def add_condition(
    patient_id: int,
    name: str,
    is_chronic: bool = True,
    start_date: str = "",
    duration_days: int | None = None,
    end_date: str = "",
    notes: str = "",
) -> int:
    start_s = start_date.strip() or _today_str()
    if is_chronic:
        dur = None
        end_s = ""
        status = "Ενεργή"
    else:
        dur = int(duration_days) if duration_days else None
        end_s = _compute_end_date(start_s, dur, end_date)
        status = "Ολοκληρωμένη" if (end_s and end_s < _today_str()) else "Ενεργή"

    now = _now_ts()
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        """INSERT INTO conditions
           (patient_id, name, is_chronic, start_date, duration_days, end_date, status, notes, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (patient_id, name.strip(), 1 if is_chronic else 0, start_s, dur, end_s, status, notes.strip(), now),
    )
    cid = c.lastrowid
    conn.commit()
    conn.close()
    return cid


def update_condition(
    condition_id: int,
    name: str,
    is_chronic: bool = True,
    start_date: str = "",
    duration_days: int | None = None,
    end_date: str = "",
    status: str | None = None,
    notes: str = "",
):
    start_s = start_date.strip() or _today_str()
    if is_chronic:
        dur = None
        end_s = ""
        st = status or "Ενεργή"
    else:
        dur = int(duration_days) if duration_days else None
        end_s = _compute_end_date(start_s, dur, end_date)
        if status:
            st = status
        else:
            st = "Ολοκληρωμένη" if (end_s and end_s < _today_str()) else "Ενεργή"

    now = _now_ts()
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        """UPDATE conditions
           SET name = ?, is_chronic = ?, start_date = ?, duration_days = ?, end_date = ?, status = ?, notes = ?, updated_at = ?
           WHERE id = ?""",
        (name.strip(), 1 if is_chronic else 0, start_s, dur, end_s, st, notes.strip(), now, condition_id),
    )
    conn.commit()
    conn.close()


def delete_condition(condition_id: int):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("UPDATE medications SET condition_id = NULL WHERE condition_id = ?", (condition_id,))
    c.execute("DELETE FROM conditions WHERE id = ?", (condition_id,))
    conn.commit()
    conn.close()


# ------------------------------------------------------------------
# Active Ingredients CRUD
# ------------------------------------------------------------------
def upsert_active_ingredient(
    name_en: str,
    name_el: str = "",
    atc_code: str = "",
    rxcui: str = "",
    drug_class: str = "",
) -> int:
    clean_en = (name_en or "").strip()
    if not clean_en:
        raise ValueError("Απαιτείται όνομα δραστικής ουσίας.")
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT id, name_el, atc_code, rxcui, drug_class FROM active_ingredients WHERE LOWER(name_en) = LOWER(?)", (clean_en,))
    row = c.fetchone()
    if row:
        ing_id = row[0]
        new_el = name_el.strip() or row[1] or ""
        new_atc = atc_code.strip() or row[2] or ""
        new_rxcui = rxcui.strip() or row[3] or ""
        new_cls = drug_class.strip() or row[4] or ""
        c.execute(
            """UPDATE active_ingredients
               SET name_el = ?, atc_code = ?, rxcui = ?, drug_class = ?
               WHERE id = ?""",
            (new_el, new_atc, new_rxcui, new_cls, ing_id),
        )
    else:
        c.execute(
            """INSERT INTO active_ingredients (name_en, name_el, atc_code, rxcui, drug_class)
               VALUES (?, ?, ?, ?, ?)""",
            (clean_en, name_el.strip(), atc_code.strip(), rxcui.strip(), drug_class.strip()),
        )
        ing_id = c.lastrowid
    conn.commit()
    conn.close()
    return ing_id


def get_medication_ingredients(med_id: int) -> list[dict]:
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        """SELECT ai.id, ai.name_en, ai.name_el, ai.atc_code, ai.rxcui, ai.drug_class, mi.strength, mi.unit
           FROM medication_ingredients mi
           JOIN active_ingredients ai ON mi.ingredient_id = ai.id
           WHERE mi.med_id = ?
           ORDER BY mi.id ASC""",
        (med_id,),
    )
    rows = c.fetchall()
    conn.close()
    return [
        {
            "ingredient_id": r[0],
            "name_en": r[1],
            "name_el": r[2] or "",
            "atc_code": r[3] or "",
            "rxcui": r[4] or "",
            "drug_class": r[5] or "",
            "strength": r[6] or "",
            "unit": r[7] or "mg",
        }
        for r in rows
    ]


def set_medication_ingredients(med_id: int, ingredients: list[dict]):
    """Replace all active ingredients for a medication.
    Each item in `ingredients`: {name_en, name_el?, strength?, unit?, atc_code?, rxcui?, drug_class?}
    """
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("DELETE FROM medication_ingredients WHERE med_id = ?", (med_id,))
    conn.commit()
    conn.close()

    for item in ingredients or []:
        name_en = (item.get("name_en") or "").strip()
        if not name_en:
            continue
        ing_id = upsert_active_ingredient(
            name_en=name_en,
            name_el=item.get("name_el", ""),
            atc_code=item.get("atc_code", ""),
            rxcui=item.get("rxcui", ""),
            drug_class=item.get("drug_class", ""),
        )
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute(
            """INSERT INTO medication_ingredients (med_id, ingredient_id, strength, unit)
               VALUES (?, ?, ?, ?)""",
            (med_id, ing_id, str(item.get("strength", "")).strip(), (item.get("unit") or "mg").strip()),
        )
        conn.commit()
        conn.close()


def get_all_active_ingredients() -> list[dict]:
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT id, name_en, name_el, atc_code, rxcui, drug_class FROM active_ingredients ORDER BY name_en COLLATE NOCASE ASC")
    rows = c.fetchall()
    conn.close()
    return [
        {
            "id": r[0],
            "name_en": r[1],
            "name_el": r[2] or "",
            "atc_code": r[3] or "",
            "rxcui": r[4] or "",
            "drug_class": r[5] or "",
        }
        for r in rows
    ]


# ------------------------------------------------------------------
# Allergies CRUD
# ------------------------------------------------------------------
def get_allergies(patient_id: int | None = None) -> list[dict]:
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    query = """SELECT id, patient_id, target_type, ingredient_id, target_name, severity, reaction_notes, diagnosed_date, updated_at
               FROM allergies WHERE 1=1"""
    params = []
    if patient_id is not None:
        query += " AND patient_id = ?"
        params.append(patient_id)
    query += " ORDER BY CASE severity WHEN 'Σοβαρή' THEN 0 WHEN 'Μέτρια' THEN 1 ELSE 2 END, target_name COLLATE NOCASE ASC"
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    return [
        {
            "id": r[0],
            "patient_id": r[1],
            "target_type": r[2] or "substance",
            "ingredient_id": r[3],
            "target_name": r[4],
            "severity": r[5] or "Μέτρια",
            "reaction_notes": r[6] or "",
            "diagnosed_date": r[7] or "",
            "updated_at": r[8] or "",
        }
        for r in rows
    ]


def add_allergy(
    patient_id: int,
    target_type: str,
    target_name: str,
    severity: str = "Μέτρια",
    reaction_notes: str = "",
    diagnosed_date: str = "",
    ingredient_id: int | None = None,
) -> int:
    now = _now_ts()
    if target_type == "substance" and ingredient_id is None and target_name.strip():
        ingredient_id = upsert_active_ingredient(target_name.strip())
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        """INSERT INTO allergies
           (patient_id, target_type, ingredient_id, target_name, severity, reaction_notes, diagnosed_date, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            patient_id,
            target_type,
            ingredient_id,
            target_name.strip(),
            severity,
            reaction_notes.strip(),
            diagnosed_date.strip(),
            now,
        ),
    )
    aid = c.lastrowid
    conn.commit()
    conn.close()
    return aid


def delete_allergy(allergy_id: int):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("DELETE FROM allergies WHERE id = ?", (allergy_id,))
    conn.commit()
    conn.close()


# ------------------------------------------------------------------
# Catalog Cache CRUD (Online/Local Drug Lookup)
# ------------------------------------------------------------------
def get_cached_drug(brand_name: str) -> dict | None:
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        "SELECT brand_name, ingredients_json, drug_class, source, updated_at FROM med_catalog_cache WHERE LOWER(brand_name) = LOWER(?)",
        (brand_name.strip(),),
    )
    row = c.fetchone()
    conn.close()
    if not row:
        return None
    try:
        ings = json.loads(row[1])
    except Exception:
        ings = []
    return {
        "brand_name": row[0],
        "ingredients": ings,
        "drug_class": row[2] or "",
        "source": row[3] or "cache",
        "updated_at": row[4] or "",
    }


def save_cached_drug(brand_name: str, ingredients: list[dict], drug_class: str = "", source: str = "online"):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        """INSERT INTO med_catalog_cache (brand_name, ingredients_json, drug_class, source, updated_at)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(brand_name) DO UPDATE SET
               ingredients_json = excluded.ingredients_json,
               drug_class = excluded.drug_class,
               source = excluded.source,
               updated_at = excluded.updated_at""",
        (brand_name.strip(), json.dumps(ingredients, ensure_ascii=False), drug_class.strip(), source, _now_ts()),
    )
    conn.commit()
    conn.close()


# ------------------------------------------------------------------
# Medications CRUD
# ------------------------------------------------------------------
def add_medication(
    name: str,
    med_type: str,
    pieces_per_box: int,
    current_boxes: int = 0,
    current_pieces: float = 0.0,
    dosage: float | None = None,
    dose_amount: float = 1.0,
    schedule_times: str = "Πρωί",
    frequency_type: str = "daily",
    frequency_value: str = "1",
    meal_relation: str = "Οποτεδήποτε",
    patient_id: int | None = None,
    condition_id: int | None = None,
    ingredients: list[dict] | None = None,
    is_active: bool = True,
):
    if dosage is None:
        dosage = _compute_daily_equivalent(dose_amount, schedule_times, frequency_type, frequency_value)
    if patient_id == 0:
        patient_id = None
    elif patient_id is None:
        patient_id = get_default_patient_id()

    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    inv_date = _today_str()
    now_ts = _now_ts()
    c.execute(
        """INSERT INTO medications
           (name, type, pieces_per_box, current_boxes, current_pieces, inventory_date, updated_at, patient_id, condition_id, is_active)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            name,
            med_type,
            int(pieces_per_box),
            int(current_boxes),
            float(current_pieces),
            inv_date,
            now_ts,
            patient_id,
            condition_id,
            1 if is_active else 0,
        ),
    )
    med_id = c.lastrowid
    c.execute(
        """INSERT INTO dosages
           (med_id, dosage_per_day, dose_amount, schedule_times, frequency_type, frequency_value, meal_relation)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            med_id,
            float(dosage),
            float(dose_amount),
            schedule_times,
            frequency_type,
            frequency_value,
            meal_relation,
        ),
    )
    conn.commit()
    conn.close()

    if ingredients is not None:
        set_medication_ingredients(med_id, ingredients)
    return med_id


def get_all_medications(patient_id: int | None = None):
    """Return list of tuples:
    (id, name, type, ppb, boxes, pieces, dosage_per_day, inv_date,
     dose_amount, schedule_times, frequency_type, frequency_value, meal_relation,
     patient_id, patient_name, patient_color,
     condition_id, condition_name, condition_is_chronic, condition_start_date, condition_end_date, condition_duration_days, condition_status)
    """
    refresh_condition_statuses()
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    query = """
        SELECT m.id, m.name, m.type, m.pieces_per_box, m.current_boxes, m.current_pieces,
               COALESCE(d.dosage_per_day, 0), m.inventory_date,
               COALESCE(d.dose_amount, COALESCE(d.dosage_per_day, 0)),
               COALESCE(d.schedule_times, 'Πρωί'),
               COALESCE(d.frequency_type, 'daily'),
               COALESCE(d.frequency_value, '1'),
               COALESCE(d.meal_relation, 'Οποτεδήποτε'),
               m.patient_id,
               CASE WHEN m.patient_id IS NULL THEN 'Κοινό Απόθεμα' ELSE COALESCE(p.name, 'Κύριος Ασθενής') END,
               CASE WHEN m.patient_id IS NULL THEN '#64748b' ELSE COALESCE(p.color_hex, '#10b981') END,
               m.condition_id,
               COALESCE(cond.name, ''),
               COALESCE(cond.is_chronic, 1),
               COALESCE(cond.start_date, ''),
               COALESCE(cond.end_date, ''),
               cond.duration_days,
               COALESCE(cond.status, 'Ενεργή'),
               COALESCE(m.is_active, 1)
        FROM medications m
        LEFT JOIN dosages d ON m.id = d.med_id
        LEFT JOIN patients p ON m.patient_id = p.id
        LEFT JOIN conditions cond ON m.condition_id = cond.id
    """
    params = []
    if patient_id == 0:
        query += " WHERE m.patient_id IS NULL"
    elif patient_id is not None:
        query += " WHERE m.patient_id = ?"
        params.append(patient_id)
    query += " ORDER BY m.name COLLATE NOCASE ASC"
    c.execute(query, params)
    meds = c.fetchall()
    conn.close()
    return meds


def update_medication(
    med_id: int,
    name: str,
    med_type: str,
    pieces_per_box: int,
    current_boxes: int,
    current_pieces: float,
    dosage: float | None = None,
    dose_amount: float = 1.0,
    schedule_times: str = "Πρωί",
    frequency_type: str = "daily",
    frequency_value: str = "1",
    meal_relation: str = "Οποτεδήποτε",
    patient_id: int | None = None,
    condition_id: int | None = None,
    ingredients: list[dict] | None = None,
    is_active: bool = True,
):
    if dosage is None:
        dosage = _compute_daily_equivalent(dose_amount, schedule_times, frequency_type, frequency_value)

    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    inv_date = _today_str()
    now_ts = _now_ts()

    if patient_id == 0:
        patient_id = None
    elif patient_id is None:
        c.execute("SELECT patient_id FROM medications WHERE id = ?", (med_id,))
        r = c.fetchone()
        patient_id = r[0] if r and r[0] else get_default_patient_id()

    c.execute(
        """UPDATE medications
           SET name=?, type=?, pieces_per_box=?, current_boxes=?, current_pieces=?,
               inventory_date=?, updated_at=?, patient_id=?, condition_id=?, is_active=?
           WHERE id=?""",
        (
            name,
            med_type,
            int(pieces_per_box),
            int(current_boxes),
            float(current_pieces),
            inv_date,
            now_ts,
            patient_id,
            condition_id,
            1 if is_active else 0,
            med_id,
        ),
    )

    c.execute("SELECT id FROM dosages WHERE med_id = ?", (med_id,))
    if c.fetchone():
        c.execute(
            """UPDATE dosages
               SET dosage_per_day=?, dose_amount=?, schedule_times=?,
                   frequency_type=?, frequency_value=?, meal_relation=?
               WHERE med_id=?""",
            (
                float(dosage),
                float(dose_amount),
                schedule_times,
                frequency_type,
                frequency_value,
                meal_relation,
                med_id,
            ),
        )
    else:
        c.execute(
            """INSERT INTO dosages
               (med_id, dosage_per_day, dose_amount, schedule_times, frequency_type, frequency_value, meal_relation)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                med_id,
                float(dosage),
                float(dose_amount),
                schedule_times,
                frequency_type,
                frequency_value,
                meal_relation,
            ),
        )

    conn.commit()
    conn.close()

    if ingredients is not None:
        set_medication_ingredients(med_id, ingredients)


def delete_medication(med_id: int):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("DELETE FROM medication_ingredients WHERE med_id=?", (med_id,))
    c.execute("DELETE FROM medications WHERE id=?", (med_id,))
    c.execute("DELETE FROM dosages WHERE med_id=?", (med_id,))
    conn.commit()
    conn.close()


def update_stock(med_id: int, boxes: int, pieces: float, inventory_date: str | None = None):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    inv_date = (inventory_date or "").strip() or _today_str()
    now_ts = _now_ts()
    c.execute(
        "UPDATE medications SET current_boxes = ?, current_pieces = ?, inventory_date = ?, updated_at = ? WHERE id = ?",
        (int(boxes), float(pieces), inv_date, now_ts, med_id),
    )
    conn.commit()
    conn.close()


# ------------------------------------------------------------------
# Export / Import / Merge (Schema v1 + Schema v2)
# ------------------------------------------------------------------
def export_data(patient_id: int | None = None) -> list[dict]:
    """Export flat medication list (compatible with v1 & v2)."""
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    query = """
        SELECT m.id, m.name, m.type, m.pieces_per_box, m.current_boxes, m.current_pieces,
               COALESCE(d.dosage_per_day, 0),
               COALESCE(d.dose_amount, COALESCE(d.dosage_per_day, 0)),
               COALESCE(d.schedule_times, 'Πρωί'),
               COALESCE(d.frequency_type, 'daily'),
               COALESCE(d.frequency_value, '1'),
               COALESCE(d.meal_relation, 'Οποτεδήποτε'),
               m.inventory_date,
               m.updated_at,
               CASE WHEN m.patient_id IS NULL THEN '' ELSE COALESCE(p.name, 'Κύριος Ασθενής') END,
               COALESCE(cond.name, ''),
               COALESCE(m.is_active, 1)
        FROM medications m
        LEFT JOIN dosages d ON m.id = d.med_id
        LEFT JOIN patients p ON m.patient_id = p.id
        LEFT JOIN conditions cond ON m.condition_id = cond.id
    """
    params = []
    if patient_id == 0:
        query += " WHERE m.patient_id IS NULL"
    elif patient_id is not None:
        query += " WHERE m.patient_id = ?"
        params.append(patient_id)
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()

    data = []
    for row in rows:
        med_id = row[0]
        ings = get_medication_ingredients(med_id)
        data.append(
            {
                "name": row[1],
                "type": row[2],
                "pieces_per_box": row[3],
                "current_boxes": row[4],
                "current_pieces": row[5],
                "dosage_per_day": row[6],
                "dose_amount": row[7],
                "schedule_times": row[8],
                "frequency_type": row[9],
                "frequency_value": row[10],
                "meal_relation": row[11],
                "inventory_date": row[12],
                "updated_at": row[13],
                "patient_name": row[14],
                "is_common_stock": (row[14] == ""),
                "condition_name": row[15],
                "is_active": bool(row[16]),
                "ingredients": [
                    {
                        "name_en": i["name_en"],
                        "name_el": i["name_el"],
                        "strength": i["strength"],
                        "unit": i["unit"],
                        "drug_class": i["drug_class"],
                        "atc_code": i["atc_code"],
                        "rxcui": i["rxcui"],
                    }
                    for i in ings
                ],
            }
        )
    return data


def export_data_v2(patient_id: int | None = None) -> dict:
    """Export full Schema v2 JSON bundle (patients, conditions, allergies, medications)."""
    patients = [get_patient(patient_id)] if patient_id is not None else get_all_patients()
    patients = [p for p in patients if p]
    p_name_map = {p["id"]: p["name"] for p in patients}

    conditions = get_conditions(patient_id=patient_id)
    allergies = get_allergies(patient_id=patient_id)
    meds = export_data(patient_id=patient_id)

    return {
        "schema_version": 2,
        "app": "Pharmopheleia",
        "inventory_date": _today_str(),
        "patients": [
            {
                "name": p["name"],
                "birth_date": p["birth_date"],
                "color_hex": p["color_hex"],
                "notes": p["notes"],
                "updated_at": p["updated_at"],
            }
            for p in patients
        ],
        "conditions": [
            {
                "patient_name": p_name_map.get(cd["patient_id"], "Κύριος Ασθενής"),
                "name": cd["name"],
                "is_chronic": cd["is_chronic"],
                "start_date": cd["start_date"],
                "duration_days": cd["duration_days"],
                "end_date": cd["end_date"],
                "status": cd["status"],
                "notes": cd["notes"],
                "updated_at": cd["updated_at"],
            }
            for cd in conditions
        ],
        "allergies": [
            {
                "patient_name": p_name_map.get(al["patient_id"], "Κύριος Ασθενής"),
                "target_type": al["target_type"],
                "target_name": al["target_name"],
                "severity": al["severity"],
                "reaction_notes": al["reaction_notes"],
                "diagnosed_date": al["diagnosed_date"],
                "updated_at": al["updated_at"],
            }
            for al in allergies
        ],
        "medications": meds,
    }


def _ensure_patient_by_name(name: str, p_info: dict | None = None) -> int:
    clean = (name or "").strip() or "Κύριος Ασθενής"
    for p in get_all_patients():
        if p["name"].strip().lower() == clean.lower():
            if p_info and p_info.get("updated_at", "") > (p.get("updated_at") or ""):
                update_patient(
                    p["id"],
                    clean,
                    p_info.get("birth_date", p["birth_date"]),
                    p_info.get("color_hex", p["color_hex"]),
                    p_info.get("notes", p["notes"]),
                )
            return p["id"]
    if p_info:
        return add_patient(
            clean,
            p_info.get("birth_date", ""),
            p_info.get("color_hex", "#10b981"),
            p_info.get("notes", ""),
        )
    return add_patient(clean)


def _find_or_create_condition(patient_id: int, cond_name: str, c_info: dict | None = None) -> int | None:
    clean = (cond_name or "").strip()
    if not clean:
        return None
    search_pid = patient_id if patient_id > 0 else None
    for cd in get_conditions(patient_id=search_pid):
        if cd["name"].strip().lower() == clean.lower():
            return cd["id"]
    target_pid = patient_id if patient_id > 0 else get_default_patient_id()
    if c_info:
        return add_condition(
            patient_id=target_pid,
            name=clean,
            is_chronic=bool(c_info.get("is_chronic", True)),
            start_date=c_info.get("start_date", ""),
            duration_days=c_info.get("duration_days"),
            end_date=c_info.get("end_date", ""),
            notes=c_info.get("notes", ""),
        )
    return add_condition(patient_id=target_pid, name=clean, is_chronic=True)


def merge_data(data_list: list[dict], fallback_inv_date: str | None = None) -> tuple[int, int, int]:
    """Bidirectional smart merge by (patient_id, medication name); newest updated_at wins.
    Returns (added_count, updated_count, kept_count).
    """
    if not fallback_inv_date:
        fallback_inv_date = _today_str()

    default_pid = get_default_patient_id()

    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT id, name, updated_at, inventory_date, COALESCE(patient_id, 0) FROM medications")
    existing = {}
    for mid, mname, mupd, minv, mpid in c.fetchall():
        key = (mpid, (mname or "").strip().lower())
        existing[key] = (mid, mupd or (f"{minv or '1970-01-01'} 00:00:00"))
    conn.close()

    added = 0
    updated = 0
    kept = 0

    for item in data_list:
        name = (item.get("name") or "").strip()
        if not name:
            continue
        p_name = (item.get("patient_name") or "").strip()
        if item.get("is_common_stock") or ("patient_name" in item and not p_name):
            pid = 0
        elif p_name:
            pid = _ensure_patient_by_name(p_name)
        else:
            pid = default_pid
        c_name = (item.get("condition_name") or "").strip()
        cid = _find_or_create_condition(pid, c_name) if c_name else None

        key = (pid, name.lower())
        dose_amt = item.get("dose_amount", item.get("dosage_per_day", 0))
        sched_times = item.get("schedule_times", "Πρωί")
        freq_type = item.get("frequency_type", "daily")
        freq_val = str(item.get("frequency_value", "1"))
        meal_rel = item.get("meal_relation", "Οποτεδήποτε")
        dosage_day = item.get(
            "dosage_per_day",
            _compute_daily_equivalent(dose_amt, sched_times, freq_type, freq_val),
        )
        inv_date = item.get("inventory_date") or fallback_inv_date
        remote_upd = item.get("updated_at") or f"{inv_date} 00:00:00"
        ings = item.get("ingredients")

        if key not in existing:
            med_id = add_medication(
                name=name,
                med_type=item.get("type", "Δισκίο"),
                pieces_per_box=int(item.get("pieces_per_box", 0)),
                current_boxes=int(item.get("current_boxes", 0)),
                current_pieces=float(item.get("current_pieces", 0)),
                dosage=float(dosage_day),
                dose_amount=float(dose_amt),
                schedule_times=sched_times,
                frequency_type=freq_type,
                frequency_value=freq_val,
                meal_relation=meal_rel,
                patient_id=pid,
                condition_id=cid,
                ingredients=ings if isinstance(ings, list) else None,
                is_active=bool(item.get("is_active", True)),
            )
            # Preserve remote timestamps
            conn = sqlite3.connect(DB_NAME)
            c = conn.cursor()
            c.execute("UPDATE medications SET inventory_date=?, updated_at=? WHERE id=?", (inv_date, remote_upd, med_id))
            conn.commit()
            conn.close()
            existing[key] = (med_id, remote_upd)
            added += 1
        else:
            med_id, local_upd = existing[key]
            if remote_upd > local_upd:
                update_medication(
                    med_id=med_id,
                    name=name,
                    med_type=item.get("type", "Δισκίο"),
                    pieces_per_box=int(item.get("pieces_per_box", 0)),
                    current_boxes=int(item.get("current_boxes", 0)),
                    current_pieces=float(item.get("current_pieces", 0)),
                    dosage=float(dosage_day),
                    dose_amount=float(dose_amt),
                    schedule_times=sched_times,
                    frequency_type=freq_type,
                    frequency_value=freq_val,
                    meal_relation=meal_rel,
                    patient_id=pid,
                    condition_id=cid,
                    ingredients=ings if isinstance(ings, list) else None,
                )
                conn = sqlite3.connect(DB_NAME)
                c = conn.cursor()
                c.execute("UPDATE medications SET inventory_date=?, updated_at=? WHERE id=?", (inv_date, remote_upd, med_id))
                conn.commit()
                conn.close()
                updated += 1
            else:
                kept += 1

    return added, updated, kept


def merge_data_v2(payload: dict | list, fallback_inv_date: str | None = None) -> tuple[int, int, int]:
    """Merge a Schema v2 payload (or v1 list/dict) into the database."""
    if isinstance(payload, list):
        return merge_data(payload, fallback_inv_date)

    inv_date = payload.get("inventory_date") or fallback_inv_date or _today_str()

    # 1. Merge patients
    for p in payload.get("patients", []):
        if p.get("name"):
            _ensure_patient_by_name(p["name"], p)

    # 2. Merge conditions
    for cd in payload.get("conditions", []):
        pname = cd.get("patient_name") or "Κύριος Ασθενής"
        pid = _ensure_patient_by_name(pname)
        cname = (cd.get("name") or "").strip()
        if cname:
            _find_or_create_condition(pid, cname, cd)

    # 3. Merge allergies
    for al in payload.get("allergies", []):
        pname = al.get("patient_name") or "Κύριος Ασθενής"
        pid = _ensure_patient_by_name(pname)
        tname = (al.get("target_name") or "").strip()
        ttype = al.get("target_type", "substance")
        if not tname:
            continue
        existing_als = get_allergies(patient_id=pid)
        if not any(
            x["target_type"] == ttype and x["target_name"].strip().lower() == tname.lower()
            for x in existing_als
        ):
            add_allergy(
                patient_id=pid,
                target_type=ttype,
                target_name=tname,
                severity=al.get("severity", "Μέτρια"),
                reaction_notes=al.get("reaction_notes", ""),
                diagnosed_date=al.get("diagnosed_date", ""),
            )

    # 4. Merge medications
    meds = payload.get("medications", [])
    return merge_data(meds, inv_date)


def import_data(data_list, inventory_date: str):
    """Replace all medications (v1 compatible) or full v2 bundle."""
    if isinstance(data_list, dict) and data_list.get("schema_version") == 2:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute("DELETE FROM medication_ingredients")
        c.execute("DELETE FROM dosages")
        c.execute("DELETE FROM medications")
        c.execute("DELETE FROM conditions")
        c.execute("DELETE FROM allergies")
        c.execute("DELETE FROM patients")
        c.execute("DELETE FROM sqlite_sequence WHERE name IN ('medications', 'dosages', 'patients', 'conditions', 'allergies', 'medication_ingredients')")
        conn.commit()
        conn.close()
        merge_data_v2(data_list, inventory_date)
        return

    meds = data_list.get("medications", []) if isinstance(data_list, dict) else data_list
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("DELETE FROM medication_ingredients")
    c.execute("DELETE FROM medications")
    c.execute("DELETE FROM dosages")
    c.execute("DELETE FROM sqlite_sequence WHERE name IN ('medications', 'dosages', 'medication_ingredients')")
    conn.commit()
    conn.close()

    default_pid = get_default_patient_id()
    for item in meds:
        dose_amt = item.get("dose_amount", item.get("dosage_per_day", 0))
        sched_times = item.get("schedule_times", "Πρωί")
        freq_type = item.get("frequency_type", "daily")
        freq_val = str(item.get("frequency_value", "1"))
        meal_rel = item.get("meal_relation", "Οποτεδήποτε")
        dosage_day = item.get(
            "dosage_per_day",
            _compute_daily_equivalent(dose_amt, sched_times, freq_type, freq_val),
        )
        p_name = (item.get("patient_name") or "").strip()
        if item.get("is_common_stock") or ("patient_name" in item and not p_name):
            pid = 0
        elif p_name:
            pid = _ensure_patient_by_name(p_name)
        else:
            pid = default_pid
        c_name = (item.get("condition_name") or "").strip()
        cid = _find_or_create_condition(pid, c_name) if c_name else None
        ings = item.get("ingredients")

        med_id = add_medication(
            name=item["name"],
            med_type=item.get("type", "Δισκίο"),
            pieces_per_box=int(item.get("pieces_per_box", 0)),
            current_boxes=int(item.get("current_boxes", 0)),
            current_pieces=float(item.get("current_pieces", 0)),
            dosage=float(dosage_day),
            dose_amount=float(dose_amt),
            schedule_times=sched_times,
            frequency_type=freq_type,
            frequency_value=freq_val,
            meal_relation=meal_rel,
            patient_id=pid,
            condition_id=cid,
            ingredients=ings if isinstance(ings, list) else None,
            is_active=bool(item.get("is_active", True)),
        )
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute("UPDATE medications SET inventory_date=? WHERE id=?", (inventory_date, med_id))
        conn.commit()
        conn.close()
