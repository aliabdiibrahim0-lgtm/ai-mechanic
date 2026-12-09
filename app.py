import streamlit as st
import pandas as pd
import json
import re
import sqlite3
import os
import tempfile
import hashlib
import secrets
import uuid
import time
import urllib.parse
from datetime import datetime, date
try:
    from fpdf import FPDF
    HAS_PDF = True
except Exception:
    HAS_PDF = False
try:
    import obd
    HAS_OBD = True
except Exception:
    HAS_OBD = False
    obd = None

st.set_page_config(page_title="GARAM AI MECHANIC PRO V53", page_icon="🔧", layout="wide")
VERSION = "53.0"
DB_FILE = os.environ.get("GARAM_DB_PATH", "/data/garam.db" if os.path.exists("/data") else "garam.db")
PBKDF2_ITERATIONS = 600000
SESSION_TIMEOUT_MINUTES = 60
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_SECONDS = 300

if "lang" not in st.session_state:
    st.session_state.lang = "IT"
def T(it_text, en_text):
    return it_text if st.session_state.lang == "IT" else en_text

st.markdown("""
<style>
.stApp { background: #F8FAFC; color: #0F172A; }
section[data-testid="stSidebar"] { background: #0F172A; }
section[data-testid="stSidebar"] * { color: white !important; }
h1 { color: #1A56DB !important; font-weight: 800 !important; }
h2 { color: #1A56DB !important; font-weight: 700 !important; }
div[data-testid="stMetric"] { background: white; padding: 14px; border-radius: 12px; border: 1px solid #E2E8F0; }
.stButton>button { background: #1A56DB !important; color: white !important; font-weight: 700; padding: 14px 22px; border-radius: 12px; width: 100%; }
.stDownloadButton>button { background: #0E9F6E !important; color: white !important; font-weight: 700; padding: 10px 18px; border-radius: 10px; }
.v51-hero { background: linear-gradient(135deg, #0F172A 0%, #1A56DB 100%); padding: 30px 20px; border-radius: 20px; text-align: center; color: white !important; margin-bottom: 20px; }
.v51-hero h1 { color: white !important; font-size: 38px !important; margin: 0; }
.v51-hero p { color: #BFDBFE !important; font-size: 18px; margin-top: 10px; }
.v51-card { background: white; padding: 18px; border-radius: 16px; border: 1px solid #E2E8F0; text-align: center; box-shadow: 0 4px 12px rgba(0,0,0,0.05); }
.v51-badge { background: #FEF3C7; color: #92400E; padding: 6px 12px; border-radius: 20px; font-weight: 700; font-size: 13px; }
@media (max-width: 767px) { h1 { font-size: 28px !important; } }
</style>
""", unsafe_allow_html=True)

def hash_password(password, salt=None):
    if salt is None: salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), PBKDF2_ITERATIONS)
    return f"{salt}:{h.hex()}"
def verify_password(password, stored):
    try:
        salt, h = stored.split(":")
        new_h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), PBKDF2_ITERATIONS).hex()
        return secrets.compare_digest(new_h, h)
    except Exception: return False
def safe_pdf_text(s):
    if s is None: return ""
    s = str(s)
    for k, v in {"€": "EUR ", "🔴": "[RED]", "🟡": "[YELLOW]", "—": "-", "–": "-", "’": "'", "“": '"', "”": '"'}.items(): s = s.replace(k, v)
    return s.encode("latin-1", errors="ignore").decode("latin-1")

def get_db():
    conn = sqlite3.connect(DB_FILE, check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password_hash TEXT, role TEXT, customer_id INTEGER, created TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS customers (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, phone TEXT, created TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS vehicles (id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER, make TEXT, model TEXT, year INTEGER, engine TEXT, fuel TEXT, mileage INTEGER, vin TEXT, engine_code TEXT, ecu_id TEXT, created TEXT, FOREIGN KEY(customer_id) REFERENCES customers(id))")
    conn.execute("CREATE TABLE IF NOT EXISTS diagnoses (id INTEGER PRIMARY KEY AUTOINCREMENT, diagnosis_uuid TEXT UNIQUE, vin TEXT, vehicle TEXT, symptom TEXT, codes TEXT, date TEXT, status TEXT, evidence TEXT, report_json TEXT, customer_id INTEGER, vehicle_id INTEGER, created_by TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS evidence (id INTEGER PRIMARY KEY AUTOINCREMENT, vin TEXT, code TEXT, test_name TEXT, expected TEXT, measured TEXT, verdict TEXT, date TEXT, customer_id INTEGER, diagnosis_id TEXT, vehicle_id INTEGER, created_by TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS tests (id INTEGER PRIMARY KEY AUTOINCREMENT, component TEXT, circuit TEXT, instrument TEXT, expected TEXT, measured TEXT, result TEXT, notes TEXT, time TEXT, customer_id INTEGER, diagnosis_id TEXT, vehicle_id INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, job_number TEXT, technician TEXT, concern TEXT, repairs TEXT, verification TEXT, date TEXT, cost REAL, customer_id INTEGER, diagnosis_id TEXT, vehicle_id INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS obd_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, vin TEXT, rpm TEXT, coolant TEXT, speed TEXT, fuel_trim TEXT, voltage TEXT, codes TEXT, date TEXT, customer_id INTEGER, diagnosis_id TEXT, vehicle_id INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS dpf_gates (id INTEGER PRIMARY KEY AUTOINCREMENT, check_name TEXT, checked INTEGER, date TEXT, customer_id INTEGER, diagnosis_id TEXT, vehicle_id INTEGER, vin TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, action TEXT, date TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS login_attempts (username TEXT PRIMARY KEY, attempts INTEGER, lockout_until REAL, last_attempt TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS backups (id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT UNIQUE, created_by TEXT, created_at TEXT, size_bytes INTEGER, note TEXT)")
    conn.commit()
    for table, col, typ in [("diagnoses","diagnosis_uuid","TEXT"),("diagnoses","vehicle_id","INTEGER"),("diagnoses","created_by","TEXT"),("evidence","vehicle_id","INTEGER"),("evidence","created_by","TEXT"),("tests","customer_id","INTEGER"),("tests","diagnosis_id","TEXT"),("tests","vehicle_id","INTEGER"),("jobs","customer_id","INTEGER"),("jobs","diagnosis_id","TEXT"),("jobs","vehicle_id","INTEGER"),("obd_logs","vehicle_id","INTEGER")]:
        try:
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
            if col not in cols: conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
        except Exception: pass
    for idx_sql in ["CREATE INDEX IF NOT EXISTS idx_evidence_diag ON evidence(diagnosis_id)", "CREATE INDEX IF NOT EXISTS idx_evidence_cust ON evidence(customer_id)", "CREATE INDEX IF NOT EXISTS idx_evidence_vin ON evidence(vin)", "CREATE INDEX IF NOT EXISTS idx_diag_uuid ON diagnoses(diagnosis_uuid)", "CREATE INDEX IF NOT EXISTS idx_diag_cust ON diagnoses(customer_id)", "CREATE INDEX IF NOT EXISTS idx_obd_diag ON obd_logs(diagnosis_id)", "CREATE INDEX IF NOT EXISTS idx_veh_cust ON vehicles(customer_id)", "CREATE INDEX IF NOT EXISTS idx_veh_vin ON vehicles(vin)"]:
        try: conn.execute(idx_sql)
        except Exception: pass
    conn.commit()
    return conn
conn = get_db()

def log_audit(username, action):
    try: conn.execute("INSERT INTO audit (username, action, date) VALUES (?,?,?)", (username, action, datetime.now().isoformat(timespec="seconds"))); conn.commit()
    except Exception: pass
def is_admin(): return st.session_state.get("role") == "admin"
def is_customer(): return st.session_state.get("role") == "customer"
def can_manage(): return st.session_state.get("role") in ["admin", "mechanic"]
def validate_vin(vin):
    vin = vin.strip().upper()
    if not vin: return None, "No VIN supplied - VIN optional, but if you type it, it must be valid."
    if not re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", vin): return False, "VIN invalid. 17 chars, excludes I, O, Q. BLOCKED - Fix VIN before saving."
    return True, "VIN format accepted."

def secure_fetch(table, columns="*"):
    if is_customer():
        try:
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
            if "customer_id" not in cols: return []
            rows = conn.execute(f"SELECT {columns} FROM {table} WHERE customer_id=? ORDER BY id DESC", (st.session_state.user_customer_id,)).fetchall()
            return rows
        except Exception: return []
    else:
        try: return conn.execute(f"SELECT {columns} FROM {table} ORDER BY id DESC").fetchall()
        except Exception: return []

def check_ownership(table, row_id):
    if is_admin() or st.session_state.get("role") == "mechanic": return True
    if is_customer():
        try:
            row = conn.execute(f"SELECT customer_id FROM {table} WHERE id=?", (row_id,)).fetchone()
            if row and row[0] == st.session_state.user_customer_id: return True
            return False
        except Exception: return False
    return False

def check_diagnosis_ownership(diagnosis_uuid):
    if is_customer():
        row = conn.execute("SELECT customer_id FROM diagnoses WHERE diagnosis_uuid=?", (diagnosis_uuid,)).fetchone()
        if not row or row[0] != st.session_state.user_customer_id: return False
    return True

FAULT_TREES = {
    "P0299": {"name": "Turbo Underboost", "warning": "Do NOT replace turbo on P0299 alone.", "causes": ["Boost pipe leak", "Actuator fault", "MAP/MAF error", "Exhaust restriction", "Turbo mechanical", "Vacuum fault"], "tests": [
        {"name": "Visual boost pipes + intercooler leak check", "expected": "No leak, no oil, clamps tight", "method": "Visual + hiss.", "pass_means": "Boost leak UNLIKELY", "fail_means": "Boost leak SUPPORTED"},
        {"name": "Boost pressure - Requested vs Actual at 2500 RPM", "expected": "Actual within 0.2 bar of requested", "method": "Scan tool Requested vs Actual.", "pass_means": "Boost delivering", "fail_means": "Underboost CONFIRMED"},
        {"name": "Turbo actuator / wastegate movement", "expected": "Rod moves smoothly full travel", "method": "Ignition cycle.", "pass_means": "Actuator OK", "fail_means": "Actuator SUPPORTED"},
        {"name": "MAP sensor - KOEO", "expected": "MAP 950-1050 mbar", "method": "Scan tool MAP.", "pass_means": "MAP plausible", "fail_means": "MAP SUPPORTED"},
        {"name": "MAF at idle + 2500 RPM", "expected": "MAF rises smoothly", "method": "Scan tool MAF.", "pass_means": "MAF plausible", "fail_means": "MAF SUPPORTED"},
        {"name": "Exhaust / DPF restriction", "expected": "No high back-pressure", "method": "DPF soot + diff pressure.", "pass_means": "Exhaust UNLIKELY", "fail_means": "Exhaust SUPPORTED"},
    ]},
    "P0300": {"name": "Random Misfire", "warning": "Find WHICH cylinder first.", "causes": ["Ignition", "Fuel", "Vacuum leak", "Compression", "Sensor"], "tests": [
        {"name": "Misfire counter per cylinder", "expected": "1-2 cylinders high", "method": "Scan tool counters.", "pass_means": "Pattern tells cause", "fail_means": "Cylinder SUPPORTED"},
        {"name": "Swap test - Coil + Plug", "expected": "Misfire moves with part = faulty", "method": "Swap, clear, drive.", "pass_means": "Ruled OUT", "fail_means": "SUPPORTED"},
        {"name": "Fuel pressure + trims", "expected": "Pressure OEM spec, trims +-10%", "method": "Scan + gauge.", "pass_means": "Fuel plausible", "fail_means": "Fuel SUPPORTED"},
        {"name": "Vacuum leak - Smoke test", "expected": "No smoke leak", "method": "Smoke test.", "pass_means": "UNLIKELY", "fail_means": "SUPPORTED"},
        {"name": "Compression test", "expected": "Within OEM, within 10-15% others", "method": "Gauge.", "pass_means": "OK", "fail_means": "SUPPORTED"},
    ]},
    "P0171": {"name": "System Too Lean", "warning": "Lean != O2 sensor.", "causes": ["Vacuum leak", "Low fuel", "MAF", "PCV", "Exhaust leak"], "tests": [
        {"name": "Fuel trims idle vs 2500", "expected": "Record STFT+LTFT", "method": "Scan tool.", "pass_means": "Pattern tells cause", "fail_means": "Lean CONFIRMED"},
        {"name": "Smoke test", "expected": "No leak", "method": "Smoke test.", "pass_means": "UNLIKELY", "fail_means": "SUPPORTED"},
        {"name": "Fuel pressure", "expected": "OEM spec", "method": "Gauge.", "pass_means": "OK", "fail_means": "SUPPORTED"},
        {"name": "MAF reading", "expected": "Plausible", "method": "Scan tool.", "pass_means": "Plausible", "fail_means": "SUPPORTED"},
    ]},
    "P0420": {"name": "Catalyst Efficiency", "warning": "P0420 alone NEVER proves catalyst bad.", "causes": ["Catalyst LAST", "Exhaust leak", "O2 fault", "Misfire"], "tests": [
        {"name": "Check other codes first", "expected": "No other codes", "method": "Full scan.", "pass_means": "Valid", "fail_means": "Other cause"},
        {"name": "O2 waveform S1 vs S2", "expected": "S1 fast, S2 steady", "method": "Scope / graph.", "pass_means": "Catalyst working", "fail_means": "Catalyst SUPPORTED"},
        {"name": "Exhaust leak", "expected": "No leak", "method": "Visual.", "pass_means": "UNLIKELY", "fail_means": "SUPPORTED"},
    ]},
    "P2002": {"name": "DPF Efficiency", "warning": "DO NOT regen until Gate passed.", "causes": ["Soot", "Sensor", "Temp sensor", "Short trips", "Oil dilution"], "tests": [
        {"name": "DPF Gate - 7 checks", "expected": "All 7 passed", "method": "Gate.", "pass_means": "Passed", "fail_means": "NOT passed"},
        {"name": "Soot + diff pressure", "expected": "Record soot + mbar", "method": "Scan tool.", "pass_means": "Within limit", "fail_means": "High SUPPORTED"},
        {"name": "Oil dilution", "expected": "Oil NOT rising", "method": "Dipstick.", "pass_means": "UNLIKELY", "fail_means": "SUPPORTED"},
        {"name": "DPF temp sensors", "expected": "Temps plausible", "method": "Scan tool.", "pass_means": "Plausible", "fail_means": "SUPPORTED"},
    ]},
    "P0301": {"name": "Cylinder 1 Misfire", "warning": "Find cylinder 1 first, don't replace all coils.", "causes": ["Coil 1", "Plug 1", "Injector 1", "Compression 1"], "tests": [
        {"name": "Swap Coil 1 with Coil 2", "expected": "Misfire moves = Coil faulty", "method": "Swap, clear, drive.", "pass_means": "Coil OK", "fail_means": "Coil SUPPORTED"},
        {"name": "Compression Cylinder 1", "expected": "Within 10-15% of others", "method": "Gauge.", "pass_means": "OK", "fail_means": "SUPPORTED"},
    ]},
    "P0401": {"name": "EGR Insufficient Flow", "warning": "EGR != replace EGR. Check carbon first.", "causes": ["Carbon clog", "EGR valve", "DPF", "Sensor"], "tests": [
        {"name": "EGR valve movement", "expected": "Moves smoothly", "method": "Scan tool actuation.", "pass_means": "OK", "fail_means": "SUPPORTED"},
        {"name": "Intake carbon check", "expected": "No heavy carbon", "method": "Visual.", "pass_means": "UNLIKELY", "fail_means": "SUPPORTED"},
    ]},
    "P0115": {"name": "Coolant Temp Sensor", "warning": "Check sensor, not thermostat first.", "causes": ["Sensor", "Wiring", "Thermostat"], "tests": [
        {"name": "Coolant temp KOEO vs Ambient", "expected": "Within 5C of ambient", "method": "Scan tool.", "pass_means": "Plausible", "fail_means": "SUPPORTED"},
    ]},
    "P0562": {"name": "System Voltage Low", "warning": "Check battery + alternator, not ECU.", "causes": ["Battery", "Alternator", "Ground"], "tests": [
        {"name": "Battery voltage engine OFF", "expected": "12.4-12.7V", "method": "Multimeter.", "pass_means": "OK", "fail_means": "SUPPORTED"},
        {"name": "Charging voltage engine ON", "expected": "13.8-14.4V", "method": "Multimeter.", "pass_means": "OK", "fail_means": "SUPPORTED"},
    ]},
}
COSTS = {"P0299": (250, 900), "P0300": (100, 500), "P0171": (80, 300), "P0420": (400, 1200), "P2002": (200, 900), "P0301": (80, 350), "P0401": (150, 600), "P0115": (60, 200), "P0562": (100, 400)}
def cost_for(code):
    if code in COSTS:
        lo, hi = COSTS[code]; return f"EUR {lo} - EUR {hi}"
    return "Cost: Depends on test result"

ITALIAN_SYMPTOMS = {
    "turbo non spinge": ("P0299", "Turbo / Mancanza potenza", "Tubo intercooler rotto o attuatore bloccato"),
    "manca potenza": ("P0299", "Turbo / Mancanza potenza", "Perdita pressione turbo"),
    "non tira": ("P0299", "Turbo / Mancanza potenza", "Perdita pressione turbo"),
    "fumo nero": ("P0299", "Turbo / Fumo nero", "Troppo gasolio, poca aria - MAF o turbo"),
    "fumo bianco": ("P0300", "Fumo bianco", "Possibile guarnizione testa o iniettore"),
    "fumo blu": ("P0300", "Fumo blu - Brucia olio", "Fasce elastiche o turbo che perde olio"),
    "strattona": ("P0300", "Strattona / Misfire", "Bobina, candela o iniettore"),
    "va a 3 cilindri": ("P0300", "Va a 3 cilindri", "Un cilindro non lavora - bobina o iniettore"),
    "tremola al minimo": ("P0300", "Tremola al minimo", "Misfire o supporto motore"),
    "minimo irregolare": ("P0300", "Minimo irregolare", "Misfire o perdita aria"),
    "si spegne": ("P0300", "Si spegne", "Mancanza carburante o sensore giri"),
    "non parte": ("P0562", "Non parte", "Batteria, motorino o sensore giri"),
    "non si accende": ("P0562", "Non si accende", "Batteria scarica"),
    "gira ma non parte": ("P0300", "Gira ma non parte", "No carburante o no scintilla"),
    "si scalda": ("P0115", "Si scalda / Surriscaldamento", "Termostato, ventola o sensore temp"),
    "temperatura alta": ("P0115", "Temperatura alta", "Termostato o pompa acqua"),
    "spia temperatura": ("P0115", "Spia temperatura", "Controlla liquido + sensore"),
    "freni rumorosi": ("P0420", "Freni rumorosi", "Pastiglie finite - Controlla subito"),
    "rumore freni": ("P0420", "Rumore freni", "Pastiglie o dischi"),
    "spia motore accesa": ("P0300", "Spia motore accesa", "Leggi codice OBD - Non ignorare"),
    "spia dpf": ("P2002", "Spia DPF accesa", "DPF intasato - Non fare rigenerazione senza Gate"),
    "dpf intasato": ("P2002", "DPF intasato", "Controlla fuliggine + sensore pressione"),
    "consuma troppo": ("P0171", "Consuma troppo carburante", "MAF, sonda lambda o perdita aria"),
    "puzza di benzina": ("P0171", "Puzza di benzina", "Perdita carburante - PERICOLO, non guidare"),
    "batteria scarica": ("P0562", "Batteria scarica", "Batteria o alternatore"),
    "spia batteria": ("P0562", "Spia batteria", "Alternatore non carica - 13.8-14.4V atteso"),
}
def translate_italian_symptom(text):
    if not text: return None
    t = text.lower().strip()
    for key, (code, it_name, it_cause) in ITALIAN_SYMPTOMS.items():
        if key in t: return code, it_name, it_cause
    found = re.findall(r"[PBCU][0-9A-F]{4}", text.upper())
    if found: return found[0], "Codice OBD", "Vedi Fault Tree"
    return None
ITALIAN_COST_ADVICE = {
    "P0299": "A Osimo: EUR 250-900. A Milano: EUR 300-1100. NON cambiare turbo subito!",
    "P0300": "A Osimo: EUR 100-500. A Milano: EUR 120-600. Trova QUale cilindro prima!",
    "P0171": "A Osimo: EUR 80-300. A Milano: EUR 100-350. Spesso e perdita aria, non sonda!",
    "P0420": "A Osimo: EUR 400-1200. A Milano: EUR 500-1500. P0420 da solo NON prova catalizzatore!",
    "P2002": "A Osimo: EUR 200-900. A Milano: EUR 250-1000. NON fare rigenerazione senza Gate!",
    "P0562": "A Osimo: EUR 100-400. A Milano: EUR 120-450. Controlla batteria + alternatore!",
}

def make_pdf(report):
    pdf = FPDF(); pdf.add_page()
    pdf.set_font("Helvetica", "B", 18); pdf.cell(0, 12, safe_pdf_text("GARAM AI MECHANIC"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 8, safe_pdf_text(f"REPORT - v{VERSION} - Diagnosis: {report.get('diagnosis_id','')}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, safe_pdf_text(f"Generated: {report.get('generated','')} by {report.get('by','')}"), new_x="LMARGIN", new_y="NEXT")
    veh = report.get("vehicle", {})
    if isinstance(veh, dict):
        pdf.cell(0, 8, safe_pdf_text(f"Vehicle: {veh.get('make','')} {veh.get('model','')} {veh.get('year','')} - Vehicle ID: {veh.get('vehicle_id','')}"), new_x="LMARGIN", new_y="NEXT")
        pdf.cell(0, 8, safe_pdf_text(f"Engine: {veh.get('engine','')} Code: {veh.get('engine_code','')}"), new_x="LMARGIN", new_y="NEXT")
        pdf.cell(0, 8, safe_pdf_text(f"VIN: {veh.get('VIN','')} Fuel: {veh.get('fuel','')} Mileage: {veh.get('mileage_km','')}"), new_x="LMARGIN", new_y="NEXT")
        pdf.cell(0, 8, safe_pdf_text(f"Customer: {veh.get('customer','')} Customer ID: {veh.get('customer_id','')}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, safe_pdf_text(f"Symptom: {report.get('symptom','')}"), new_x="LMARGIN", new_y="NEXT")
    pdf.multi_cell(0, 8, safe_pdf_text(f"Status: {report.get('status','')}"))
    pdf.ln(4); pdf.set_font("Helvetica", "B", 13); pdf.cell(0, 10, safe_pdf_text("Evidence - From Database - Verified Ownership"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    for e in report.get("evidence", []):
        pdf.multi_cell(0, 6, safe_pdf_text(f"{e.get('code','')} - {e.get('test_name','')} - Measured: {e.get('measured','')} - Verdict: {e.get('verdict','')} - Diag: {e.get('diagnosis_id','')}"))
    pdf.ln(4); pdf.multi_cell(0, 6, safe_pdf_text(f"Notes: {report.get('technician_notes','')}\n\n{report.get('disclaimer','')}"))
    return bytes(pdf.output())

# ===== V53 - WHATSAPP =====
def whatsapp_link(phone, message):
    clean_phone = re.sub(r'[^0-9+]', '', str(phone))
    if clean_phone.startswith("00"):
        clean_phone = "+" + clean_phone[2:]
    if not clean_phone.startswith("+"):
        if len(clean_phone) == 10 and clean_phone.startswith("3"):
            clean_phone = "+39" + clean_phone
    encoded = urllib.parse.quote(message)
    return f"https://wa.me/{clean_phone.replace('+','')}?text={encoded}"

def make_whatsapp_message(report):
    veh = report.get("vehicle", {})
    codes = ", ".join([f["code"] for f in report.get("fault_codes", [])]) if report.get("fault_codes") else "Nessun codice"
    return f"""🔧 GARAM AI MECHANIC - DIAGNOSI V{VERSION}

🚗 Veicolo: {veh.get('make','')} {veh.get('model','')} {veh.get('year','')}
📋 Sintomo: {report.get('symptom','')}
⚠️ Codici: {codes}
✅ Stato: {report.get('status','')}

🧠 Causa probabile: Vedi report PDF allegato
💰 Stima costo Osimo: Vedi report

📄 Report completo in PDF - Chiedi al meccanico
📍 Osimo - Milano - GARAM AI MECHANIC

⚠️ Questa diagnosi è un aiuto con prove, non sostituisce il controllo in officina.
"""

if "report" not in st.session_state: st.session_state.report = None
if "current_diagnosis_uuid" not in st.session_state: st.session_state.current_diagnosis_uuid = str(uuid.uuid4())
if "selected_vehicle_id" not in st.session_state: st.session_state.selected_vehicle_id = None
if "obd_connected" not in st.session_state: st.session_state.obd_connected = False
if "current_page" not in st.session_state: st.session_state.current_page = "HOME"
if "logged_in" not in st.session_state: st.session_state.logged_in = False
if "username" not in st.session_state: st.session_state.username = ""
if "role" not in st.session_state: st.session_state.role = ""
if "user_customer_id" not in st.session_state: st.session_state.user_customer_id = None
if "last_activity" not in st.session_state: st.session_state.last_activity = time.time()
if "last_backup_token" not in st.session_state: st.session_state.last_backup_token = ""
if "show_register" not in st.session_state: st.session_state.show_register = False
if "show_login" not in st.session_state: st.session_state.show_login = False

def get_current_evidence_from_db():
    if not check_diagnosis_ownership(st.session_state.current_diagnosis_uuid): return []
    rows = conn.execute("SELECT code, test_name, expected, measured, verdict, date, diagnosis_id, vin, customer_id FROM evidence WHERE diagnosis_id=? ORDER BY id ASC", (st.session_state.current_diagnosis_uuid,)).fetchall()
    ev = []
    for r in rows: ev.append({"code": r[0], "test_name": r[1], "expected": r[2], "measured": r[3], "verdict": r[4], "date": r[5], "diagnosis_id": r[6], "vin": r[7], "customer_id": r[8]})
    return ev

def create_diagnosis_row(vehicle_id, vin, customer_id, symptom="New Diagnosis"):
    new_uuid = str(uuid.uuid4())
    st.session_state.current_diagnosis_uuid = new_uuid
    try:
        conn.execute("INSERT INTO diagnoses (diagnosis_uuid, vin, vehicle, symptom, codes, date, status, evidence, report_json, customer_id, vehicle_id, created_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (new_uuid, vin.upper() if vin else "", "", symptom, "", datetime.now().strftime("%Y-%m-%d %H:%M"), "STARTED - No evidence yet", "[]", "{}", customer_id, vehicle_id, st.session_state.username))
        conn.commit()
    except Exception as e: st.error(f"Could not create diagnosis row: {e}")
    return new_uuid

def get_selected_vehicle():
    vid = st.session_state.selected_vehicle_id
    if vid is None: return None
    row = conn.execute("SELECT id, customer_id, make, model, year, engine, fuel, mileage, vin, engine_code, ecu_id FROM vehicles WHERE id=?", (vid,)).fetchone()
    if not row: return None
    if is_customer() and row[1] != st.session_state.user_customer_id: return None
    return {"id": row[0], "customer_id": row[1], "make": row[2], "model": row[3], "year": row[4], "engine": row[5], "fuel": row[6], "mileage": row[7], "vin": row[8], "engine_code": row[9], "ecu_id": row[10]}

user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
if user_count == 0:
    st.title(f"GARAM AI MECHANIC - V{VERSION} SETUP")
    st.subheader("First Run - Create Administrator")
    st.warning("No users yet. Create Admin. Password hashed PBKDF2 600k.")
    su = st.text_input("Admin Username"); sp = st.text_input("Admin Password - min 8 chars", type="password"); sp2 = st.text_input("Repeat Password", type="password")
    if st.button("CREATE ADMIN", type="primary"):
        if not su or len(sp) < 8: st.error("Username + min 8 chars.")
        elif sp != sp2: st.error("Passwords do not match.")
        else:
            conn.execute("INSERT INTO users (username, password_hash, role, customer_id, created) VALUES (?,?,?,?,?)", (su.strip(), hash_password(sp), "admin", None, datetime.now().isoformat(timespec="seconds"))); conn.commit(); st.success("Admin created. Log in."); st.rerun()
    st.stop()

# ===== V51 LANDING =====
if not st.session_state.logged_in and not st.session_state.show_register and not st.session_state.show_login:
    c_lang1, c_lang2 = st.columns([4, 1])
    with c_lang2:
        lang_choice = st.selectbox("Lingua / Language", ["Italiano", "English"], index=0 if st.session_state.lang == "IT" else 1)
        st.session_state.lang = "IT" if "Italiano" in lang_choice else "EN"
    st.markdown(f"""
    <div class="v51-hero">
        <div style="font-size:50px;">🔧</div>
        <h1>GARAM AI MECHANIC</h1>
        <p>{T("Diagnosi Auto con Intelligenza Artificiale in 2 Minuti", "AI Car Diagnosis in 2 Minutes")}</p>
        <p style="font-size:14px;">{T("Per Meccanici - Per Officine - Per Chi Compra Auto Usate", "For Mechanics - For Garages - For Used Car Buyers")}</p>
        <span class="v51-badge">⭐ V{VERSION} - FULL SOFTWARE - OSIMO - MILANO</span>
    </div>
    """, unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)
    with c1: st.markdown(f"""<div class="v51-card"><div style="font-size:32px;">🚗</div><h3>{T("1. Inserisci Problema", "1. Enter Problem")}</h3><p>{T("Scrivi il sintomo o il codice. Es: P0299, rumore, spia accesa.", "Type symptom or code. Ex: P0299, noise, warning light.")}</p></div>""", unsafe_allow_html=True)
    with c2: st.markdown(f"""<div class="v51-card"><div style="font-size:32px;">🧠</div><h3>{T("2. AI Analizza", "2. AI Analyzes")}</h3><p>{T("L'AI ti dice 3 cause + test da fare + costo a Osimo.", "AI gives 3 causes + tests + cost in Osimo.")}</p></div>""", unsafe_allow_html=True)
    with c3: st.markdown(f"""<div class="v51-card"><div style="font-size:32px;">📄</div><h3>{T("3. Scarica Report PDF", "3. Download PDF Report")}</h3><p>{T("Report professionale con prove. Mostralo al cliente.", "Professional report with evidence.")}</p></div>""", unsafe_allow_html=True)
    st.markdown("<br>", unsafe_allow_html=True)
    st.subheader(T("💰 Quanto Costa?", "💰 How Much?"))
    p1, p2 = st.columns(2)
    with p1: st.markdown(f"""<div class="v51-card"><h3>{T("Per Privati", "For Car Owners")}</h3><p style="font-size:28px; font-weight:800; color:#1A56DB;">€10 / {T("diagnosi", "diagnosis")}</p><p>{T("• 1 Diagnosi completa<br>• Report PDF<br>• Stima costo Osimo/Milano", "• 1 Full Diagnosis<br>• PDF Report<br>• Cost estimate")}</p></div>""", unsafe_allow_html=True)
    with p2: st.markdown(f"""<div class="v51-card" style="border:2px solid #1A56DB;"><h3>{T("Per Officine ⭐", "For Garages ⭐")}</h3><p style="font-size:28px; font-weight:800; color:#0E9F6E;">€50 / {T("mese", "month")}</p><p>{T("• Diagnosi illimitate<br>• Tutti i clienti<br>• Backup + PDF illimitati", "• Unlimited Diagnoses<br>• All Customers<br>• Unlimited Backup")}</p></div>""", unsafe_allow_html=True)
    st.markdown("<br>", unsafe_allow_html=True)
    b1, b2 = st.columns(2)
    with b1:
        if st.button(T("🔐 ACCEDI - LOGIN", "🔐 LOGIN"), type="primary"):
            st.session_state.show_login = True; st.rerun()
    with b2:
        if st.button(T("✨ CREA ACCOUNT GRATIS", "✨ CREATE FREE ACCOUNT")):
            st.session_state.show_register = True; st.rerun()
    st.caption(T("GARAM V53 - Non sostituisce la diagnosi del meccanico. E un aiuto con prove. | Osimo - Milano - Italia", "GARAM V53 - Not a replacement for mechanic diagnosis."))
    st.stop()

if not st.session_state.logged_in and st.session_state.show_register:
    st.title("GARAM AI MECHANIC - CREATE ACCOUNT")
    st.subheader("V53 - Customer Registration - You will be CUSTOMER, not Admin")
    ru = st.text_input("Choose Username")
    rp = st.text_input("Password - min 8 chars", type="password")
    rp2 = st.text_input("Repeat Password", type="password")
    cust_name = st.text_input("Your Full Name")
    cust_phone = st.text_input("Your Phone")
    if st.button("CREATE MY ACCOUNT", type="primary"):
        if not ru or len(rp) < 8: st.error("Username + min 8 chars")
        elif rp != rp2: st.error("Passwords do not match")
        elif not cust_name: st.error("Enter your name")
        else:
            try:
                conn.execute("INSERT INTO customers (name, phone, created) VALUES (?,?,?)", (cust_name, cust_phone, datetime.now().isoformat(timespec="seconds")))
                new_cust_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
                conn.execute("INSERT INTO users (username, password_hash, role, customer_id, created) VALUES (?,?,?,?,?)", (ru.strip(), hash_password(rp), "customer", new_cust_id, datetime.now().isoformat(timespec="seconds")))
                conn.commit(); st.success(f"Account created! You are CUSTOMER. Now Login. Customer ID: {new_cust_id}"); st.session_state.show_register = False; st.rerun()
            except Exception as e: st.error(f"Username already exists: {e}")
    if st.button("Back to Home"):
        st.session_state.show_register = False; st.rerun()
    st.stop()

if not st.session_state.logged_in:
    if st.button(T("⬅ Torna alla Home", "⬅ Back to Home")):
        st.session_state.show_login = False; st.rerun()
    st.title("GARAM AI MECHANIC"); st.subheader(f"V{VERSION} - Secure Login - DB Lockout")
    lu = st.text_input("Username"); lp = st.text_input("Password", type="password")
    if st.button("LOGIN", type="primary"):
        uname = lu.strip()
        lock = conn.execute("SELECT attempts, lockout_until FROM login_attempts WHERE username=?", (uname,)).fetchone()
        if lock and lock[1] and time.time() < lock[1]:
            st.error(f"Account locked. Try again in {int(lock[1]-time.time())} seconds.")
        else:
            row = conn.execute("SELECT username, password_hash, role, customer_id FROM users WHERE username=?", (uname,)).fetchone()
            if row and verify_password(lp, row[1]):
                conn.execute("DELETE FROM login_attempts WHERE username=?", (uname,)); conn.commit()
                st.session_state.logged_in = True; st.session_state.username = row[0]; st.session_state.role = row[2]; st.session_state.user_customer_id = row[3]; st.session_state.current_page = "HOME"; st.session_state.last_activity = time.time(); st.session_state.show_login = False
                log_audit(row[0], f"LOGIN as {row[2]}"); st.success(f"Welcome {row[0]} - {row[2]}"); st.rerun()
            else:
                attempts = (lock[0] + 1) if lock else 1
                lock_until = (time.time() + LOCKOUT_SECONDS) if attempts >= MAX_LOGIN_ATTEMPTS else 0
                if lock: conn.execute("UPDATE login_attempts SET attempts=?, lockout_until=?, last_attempt=? WHERE username=?", (attempts if attempts < MAX_LOGIN_ATTEMPTS else 0, lock_until, datetime.now().isoformat(timespec="seconds"), uname))
                else: conn.execute("INSERT INTO login_attempts (username, attempts, lockout_until, last_attempt) VALUES (?,?,?,?)", (uname, attempts, lock_until, datetime.now().isoformat(timespec="seconds")))
                conn.commit()
                st.error(f"Invalid login. Attempt {attempts}/{MAX_LOGIN_ATTEMPTS}" if not lock_until else "Too many failed attempts. Locked 5 min.")
    if st.button("I DON'T HAVE ACCOUNT - REGISTER"):
        st.session_state.show_register = True; st.rerun()
    st.caption("V53: PBKDF2 600k + DB lockout + 60 min expiry.")
    st.stop()

if time.time() - st.session_state.last_activity > SESSION_TIMEOUT_MINUTES * 60:
    st.session_state.logged_in = False; st.session_state.username = ""; st.session_state.role = ""; st.warning("Session expired after 60 min. Log in again."); st.rerun()
st.session_state.last_activity = time.time()

st.sidebar.title("GARAM AI MECHANIC")
st.sidebar.caption(f"V{VERSION} - {st.session_state.username} - {st.session_state.role.upper()}")
st.sidebar.caption(f"Diagnosis UUID: {st.session_state.current_diagnosis_uuid[:8]}... (full UUID in DB)")
if st.sidebar.button("LOGOUT"):
    log_audit(st.session_state.username, "LOGOUT"); st.session_state.logged_in = False; st.session_state.username = ""; st.session_state.role = ""; st.session_state.user_customer_id = None; st.session_state.current_page = "HOME"; st.rerun()

make = "Unknown"; model = ""; year = 2018; engine = ""; engine_code = ""; ecu_id = ""; fuel = "Unknown"; mileage = 120000; vin = ""
selected_cust_id = st.session_state.user_customer_id if is_customer() else None
selected_cust_name = "Walk-in"
if is_customer():
    menu = ["HOME - My Vehicles", "My Reports", "10. Reports"]
    st.sidebar.info("Customer - ONLY your vehicles.")
    cust_vehicles = secure_fetch("vehicles", "id, customer_id, make, model, year, engine, fuel, mileage, vin, engine_code, ecu_id")
    if cust_vehicles:
        vopt = st.sidebar.selectbox("My Vehicle - Select Active Vehicle", [f"{v[0]} - {v[2]} {v[3]} - VIN {v[8]}" for v in cust_vehicles])
        try:
            vid = int(vopt.split(" - ")[0]); st.session_state.selected_vehicle_id = vid
            vrow = [v for v in cust_vehicles if v[0] == vid][0]
            make, model, year, engine, fuel, mileage, vin, engine_code, ecu_id = vrow[2], vrow[3], vrow[4], vrow[5], vrow[6], vrow[7], vrow[8], vrow[9], vrow[10]
            selected_cust_id = st.session_state.user_customer_id
        except Exception: pass
    page_choice = st.sidebar.radio("CHOOSE SECTION", menu, index=0)
    st.session_state.current_page = "HOME" if page_choice.startswith("HOME") else page_choice
else:
    menu = ["HOME - Dashboard", "1. Diagnosis - Fault Tree", "2. OBD-II Library", "3. Live OBD Connection", "4. Live Data CSV", "5. Guided Tests + DPF Gate", "6. Wiring Tests + Evidence", "7. Service Planner", "8. ECU Support", "9. Customers & Database", "10. Reports"]
    if is_admin(): menu.append("ADMIN - Users & Backups")
    page_choice = st.sidebar.radio("CHOOSE SECTION", menu, index=0)
    st.session_state.current_page = "HOME" if page_choice.startswith("HOME") else page_choice
    st.sidebar.divider()
    st.sidebar.subheader("Customer")
    new_cust_name = st.sidebar.text_input("New customer name"); new_cust_phone = st.sidebar.text_input("New customer phone")
    if st.sidebar.button("Save New Customer"):
        if new_cust_name:
            conn.execute("INSERT INTO customers (name, phone, created) VALUES (?,?,?)", (new_cust_name, new_cust_phone, datetime.now().isoformat(timespec="minutes"))); conn.commit(); log_audit(st.session_state.username, f"Created customer {new_cust_name}"); st.sidebar.success(f"Saved {new_cust_name}"); st.rerun()
        else: st.sidebar.warning("Enter name first")
    cust_rows = secure_fetch("customers", "id, name, phone")
    cust_options = ["Walk-in"] + [f"{r[0]} - {r[1]} ({r[2]})" for r in cust_rows]
    selected_cust = st.sidebar.selectbox("Select Customer", cust_options)
    if selected_cust != "Walk-in":
        try: selected_cust_id = int(selected_cust.split(" - ")[0]); selected_cust_name = selected_cust
        except Exception: pass
    st.session_state.selected_cust_id = selected_cust_id; st.session_state.selected_cust_name = selected_cust_name
    st.sidebar.subheader("Vehicle - Select Active Vehicle")
    veh_list = conn.execute("SELECT id, make, model, vin FROM vehicles WHERE customer_id=? ORDER BY id DESC", (selected_cust_id,)).fetchall() if selected_cust_id else []
    if veh_list:
        vopt2 = st.sidebar.selectbox("Active Vehicle - For Report", [f"{v[0]} - {v[1]} {v[2]} - {v[3]}" for v in veh_list])
        try: st.session_state.selected_vehicle_id = int(vopt2.split(" - ")[0])
        except Exception: pass
        sel_veh = get_selected_vehicle()
        if sel_veh: make, model, year, engine, fuel, mileage, vin, engine_code, ecu_id = sel_veh["make"], sel_veh["model"], sel_veh["year"], sel_veh["engine"], sel_veh["fuel"], sel_veh["mileage"], sel_veh["vin"], sel_veh["engine_code"], sel_veh["ecu_id"]
    st.sidebar.subheader("Or Create New Vehicle - VIN Validated Before Save")
    make_in = st.sidebar.selectbox("Manufacturer", ["Unknown", "Toyota", "Ford", "Volkswagen", "BMW", "Mercedes-Benz", "Honda", "Hyundai", "Kia", "Nissan", "Renault", "Peugeot", "Fiat", "Opel", "Audi", "Volvo", "Skoda", "Seat", "Dacia", "Citroen", "Mazda", "Suzuki", "Subaru", "Land Rover", "Jeep", "Other"])
    model_in = st.sidebar.text_input("Model"); year_in = st.sidebar.number_input("Model year", min_value=1950, max_value=date.today().year + 1, value=2018)
    engine_in = st.sidebar.text_input("Engine / displacement"); engine_code_in = st.sidebar.text_input("Engine Code - CRITICAL"); ecu_id_in = st.sidebar.text_input("ECU ID")
    fuel_in = st.sidebar.selectbox("Fuel type", ["Unknown", "Petrol", "Diesel", "Hybrid", "Electric", "LPG/CNG"]); mileage_in = st.sidebar.number_input("Mileage (km)", min_value=0, max_value=2000000, value=120000, step=1000)
    vin_in = st.sidebar.text_input("VIN (optional)", max_chars=17)
    if vin_in:
        valid, msg = validate_vin(vin_in)
        if valid: st.sidebar.success(msg)
        else: st.sidebar.error(msg)
    if st.sidebar.button("Save Vehicle to Database - VIN Validated"):
        if vin_in:
            valid, msg = validate_vin(vin_in)
            if not valid: st.sidebar.error(f"BLOCKED - {msg} - Vehicle NOT saved.")
            else:
                conn.execute("INSERT INTO vehicles (customer_id, make, model, year, engine, fuel, mileage, vin, engine_code, ecu_id, created) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (selected_cust_id, make_in, model_in, int(year_in), engine_in, fuel_in, int(mileage_in), vin_in.upper(), engine_code_in, ecu_id_in, datetime.now().isoformat(timespec="minutes"))); conn.commit(); log_audit(st.session_state.username, f"Saved vehicle {make_in} {model_in} VIN {vin_in}"); st.sidebar.success("Vehicle saved - VIN validated."); st.rerun()
        else:
            conn.execute("INSERT INTO vehicles (customer_id, make, model, year, engine, fuel, mileage, vin, engine_code, ecu_id, created) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (selected_cust_id, make_in, model_in, int(year_in), engine_in, fuel_in, int(mileage_in), "", engine_code_in, ecu_id_in, datetime.now().isoformat(timespec="minutes"))); conn.commit(); st.sidebar.success("Vehicle saved - No VIN."); st.rerun()
    sel_veh2 = get_selected_vehicle()
    if sel_veh2: st.session_state.vehicle_data = {"make": sel_veh2["make"], "model": sel_veh2["model"], "year": sel_veh2["year"], "engine": sel_veh2["engine"], "engine_code": sel_veh2["engine_code"], "ecu_id": sel_veh2["ecu_id"], "fuel": sel_veh2["fuel"], "mileage": sel_veh2["mileage"], "vin": sel_veh2["vin"]}

if st.session_state.current_page == "HOME":
    st.title("GARAM AI MECHANIC")
    if is_customer():
        st.subheader(f"Welcome {st.session_state.username} - My Vehicles")
        my_veh = secure_fetch("vehicles", "id, customer_id, make, model, year, engine_code, vin")
        if my_veh: st.dataframe(pd.DataFrame(my_veh, columns=["ID", "CustID", "Make", "Model", "Year", "Engine Code", "VIN"]), use_container_width=True)
        else: st.info("No vehicle linked.")
        my_rep = conn.execute("SELECT date, vehicle, symptom, codes, status FROM diagnoses WHERE customer_id=? ORDER BY id DESC LIMIT 20", (st.session_state.user_customer_id,)).fetchall()
        if my_rep: st.dataframe(pd.DataFrame(my_rep, columns=["Date", "Vehicle", "Symptom", "Codes", "Status"]), use_container_width=True)
        st.stop()
    st.subheader(f"V{VERSION} - {st.session_state.role.upper()} - Secure Workshop")
    c1, c2, c3, c4 = st.columns(4)
    total_cust = len(secure_fetch("customers", "id")); total_veh = len(secure_fetch("vehicles", "id")); total_diag = len(secure_fetch("diagnoses", "id"))
    c1.metric("Customers", total_cust); c2.metric("Vehicles", total_veh); c3.metric("Diagnoses", total_diag); c4.metric("Active Vehicle ID", st.session_state.selected_vehicle_id or "None - Select One")
    st.divider()
    if st.button("START NEW DIAGNOSIS - Creates DB Row + Full UUID", type="primary"):
        sel_v = get_selected_vehicle(); vid = sel_v["id"] if sel_v else None; vvin = sel_v["vin"] if sel_v else vin; cid = sel_v["customer_id"] if sel_v else selected_cust_id
        create_diagnosis_row(vid, vvin, cid, "New Diagnosis"); st.session_state.current_page = "1. Diagnosis - Fault Tree"; st.rerun()
    st.write("V53: Diagnosis row at START. Evidence from DB. Italian + WhatsApp.")
    st.stop()

st.title("GARAM AI MECHANIC")
st.subheader(f"V{VERSION} - {st.session_state.current_page} - {st.session_state.username} ({st.session_state.role}) - Vehicle ID: {st.session_state.selected_vehicle_id}")
st.caption("V53 | Full UUID + DB Evidence + DB Lockout + Secure Queries + Backup Token + VIN + Italian + WhatsApp")
st.divider()

if is_customer():
    if st.session_state.current_page in ["My Reports", "10. Reports"]:
        st.header("My Reports - Ownership Checked")
        my_diag = conn.execute("SELECT id, date, vehicle, symptom, codes, status, diagnosis_uuid FROM diagnoses WHERE customer_id=? ORDER BY id DESC", (st.session_state.user_customer_id,)).fetchall()
        if my_diag:
            for d in my_diag: st.write(f"**{d[1]} - {d[2]} - {d[3]} - {d[4]} - {d[5]} - UUID: {d[6][:8]}...**")
        else: st.info("No reports.")
        if my_diag:
            sel = st.selectbox("Select My Report to Download PDF", [f"{d[0]} - {d[2]} - {d[4]}" for d in my_diag])
            if st.button("LOAD MY REPORT - Ownership Checked"):
                did = int(sel.split(" - ")[0])
                if not check_ownership("diagnoses", did): st.error("Access denied - Not your diagnosis.")
                else:
                    row = conn.execute("SELECT report_json FROM diagnoses WHERE id=? AND customer_id=?", (did, st.session_state.user_customer_id)).fetchone()
                    if row and row[0]: st.session_state.report = json.loads(row[0]); st.success("Report loaded."); st.rerun()
        if st.session_state.report:
            if st.session_state.report.get("vehicle", {}).get("customer_id") != st.session_state.user_customer_id: st.error("Access denied - Report not yours.")
            else:
                try: st.download_button("DOWNLOAD MY PDF", make_pdf(st.session_state.report), file_name=f"garam_{st.session_state.report.get('diagnosis_id','')}.pdf", mime="application/pdf")
                except Exception as e: st.error(str(e))
    else: st.warning("Customers only My Vehicles + My Reports.")
    st.stop()

if st.session_state.current_page == "1. Diagnosis - Fault Tree":
    if not can_manage(): st.error("Access denied."); st.stop()
    st.header(T("Diagnosi - Scrivi in Italiano", "Diagnosis - Fault Tree - DB Evidence"))
    st.info(f"Diagnosis UUID: {st.session_state.current_diagnosis_uuid} - Vehicle ID: {st.session_state.selected_vehicle_id}")
    sel_veh = get_selected_vehicle()
    if not sel_veh: st.warning("Select an Active Vehicle in sidebar first")
    else: st.success(f"Active Vehicle: {sel_veh['make']} {sel_veh['model']} - VIN {sel_veh['vin']} - ID {sel_veh['id']}")
    if st.button("START FRESH DIAGNOSIS - New UUID + New DB Row"):
        sel_v = get_selected_vehicle(); create_diagnosis_row(sel_v["id"] if sel_v else None, sel_v["vin"] if sel_v else vin, sel_v["customer_id"] if sel_v else selected_cust_id, "Fresh Diagnosis"); st.rerun()
    italian_input = st.text_input(T("✍️ Descrivi il problema in ITALIANO - Es: 'manca potenza, fumo nero, strattona'", "✍️ Describe problem in ITALIAN"), placeholder="Es: la macchina strattona e manca potenza...")
    codes_input = "P0299"
    if italian_input:
        result = translate_italian_symptom(italian_input)
        if result:
            auto_code, it_name, it_cause = result
            st.success(f"Capito! -> {auto_code} - {it_name}")
            st.info(f"Causa probabile: {it_cause}")
            st.info(f"{ITALIAN_COST_ADVICE.get(auto_code, '')}")
            codes_input = auto_code
        else: st.warning(T("Non ho capito. Prova: 'manca potenza', 'strattona', 'non parte', 'si scalda', 'spia dpf'", "Try: 'manca potenza'"))
    col1, col2 = st.columns(2)
    with col1:
        symptom = st.selectbox(T("Problema principale", "Main problem"), ["Turbo / non tira - Manca potenza", "Strattona / Va a 3 cilindri", "Non parte", "Si scalda / Temperatura alta", "Consuma troppo", "Spia batteria", "Spia freni", "Spia DPF", "Altro"])
        timing = st.selectbox(T("Quando succede?", "When?"), ["Sempre", "A freddo", "A caldo", "Al minimo", "In accelerazione", "A velocità costante", "Ogni tanto"])
    with col2:
        warnings = st.multiselect(T("Spie accese", "Warning lights"), ["Spia motore", "Pressione olio", "Temperatura", "Batteria", "ABS", "Airbag", "Cambio", "DPF", "Candelette", "Altro"])
        if not italian_input: codes_input = st.text_area("OBD-II fault codes - Try P0299", value="P0299")
    notes = st.text_area("Technician observations")
    codes = sorted(set(re.findall(r"[PBCU][0-9A-F]{4}", codes_input.upper())))
    if codes:
        for code in codes:
            if code in FAULT_TREES:
                tree = FAULT_TREES[code]
                st.subheader(f"Fault Tree: {code} - {tree['name']}"); st.warning(tree["warning"])
                for c in tree["causes"]: st.write(f"- {c} - UNPROVEN")
                for idx, t in enumerate(tree["tests"]):
                    st.write(f"**{idx+1}. {t['name']}**"); st.write(f"Expected: {t['expected']}"); st.write(f"How: {t['method']}")
                    measured = st.text_input(f"Measured - Test {idx+1} - {code}", key=f"meas_{st.session_state.current_diagnosis_uuid}_{code}_{idx}", placeholder="Example: Requested 1.4 bar, Actual 0.7 bar")
                    verdict = st.selectbox(f"Verdetto - Test {idx+1}", ["Non testato", "PASS - Nella norma", "FAIL - Fuori norma", "Inconclusivo"], key=f"verdict_{st.session_state.current_diagnosis_uuid}_{code}_{idx}")
                    if measured and verdict != "Non testato":
                        if st.button(f"Save Evidence - {code} Test {idx+1}", key=f"save_{st.session_state.current_diagnosis_uuid}_{code}_{idx}"):
                            sel_v2 = get_selected_vehicle(); vid2 = sel_v2["id"] if sel_v2 else None; vvin2 = sel_v2["vin"] if sel_v2 else vin; cid2 = sel_v2["customer_id"] if sel_v2 else selected_cust_id
                            conn.execute("INSERT INTO evidence (vin, code, test_name, expected, measured, verdict, date, customer_id, diagnosis_id, vehicle_id, created_by) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (vvin2.upper() if vvin2 else "", code, t["name"], t["expected"], measured, verdict, datetime.now().isoformat(timespec="minutes"), cid2, st.session_state.current_diagnosis_uuid, vid2, st.session_state.username)); conn.commit(); log_audit(st.session_state.username, f"Evidence {code} {verdict} Diag {st.session_state.current_diagnosis_uuid[:8]}"); st.success(f"Evidence saved - {verdict}")
                    st.write(f"If PASS: {t['pass_means']} | If FAIL: {t['fail_means']}"); st.divider()
            else: st.warning(f"{code} - No Fault Tree yet.")
    st.subheader("Evidence for THIS Diagnosis - Loaded from DB")
    cur_ev = get_current_evidence_from_db()
    if cur_ev:
        st.dataframe(pd.DataFrame(cur_ev), use_container_width=True)
        passed = sum(1 for e in cur_ev if "PASS" in e["verdict"]); failed = sum(1 for e in cur_ev if "FAIL" in e["verdict"])
        st.metric("Tests for THIS Diagnosis (DB)", f"{len(cur_ev)} - PASS: {passed} - FAIL: {failed}")
        if len(cur_ev) < 3: st.error("BLOCKED: <3 tests - Cannot conclude Replace part.")
        else: st.success("Validation passed: 3+ tests from DB.")
    else: st.info("No evidence in DB for THIS diagnosis.")
    if len(cur_ev) < 3: status = "BLOCKED - NEEDS VERIFICATION (<3 tests)"
    elif len(cur_ev) < 5: status = "PARTIALLY VERIFIED"
    else: status = "VERIFIED BY TESTS - Confirm OEM spec"
    st.write(f"**Status: {status}**")
    if st.button("GENERATE REPORT - Load Evidence from DB + Verify Ownership", type="primary"):
        db_ev = get_current_evidence_from_db()
        if len(db_ev) < 3: st.error("Cannot generate - Need 3+ evidence in DB for THIS diagnosis.")
        else:
            sel_v3 = get_selected_vehicle()
            if not sel_v3: st.error("Select Active Vehicle first")
            else:
                vehicle = {"make": sel_v3["make"], "model": sel_v3["model"], "year": sel_v3["year"], "engine": sel_v3["engine"], "engine_code": sel_v3["engine_code"], "ecu_id": sel_v3["ecu_id"], "fuel": sel_v3["fuel"], "mileage_km": sel_v3["mileage"], "VIN": sel_v3["vin"] or "Not supplied", "customer": selected_cust_name, "customer_id": sel_v3["customer_id"], "vehicle_id": sel_v3["id"]}
                report = {"application": "GARAM AI MECHANIC", "version": VERSION, "generated": datetime.now().isoformat(timespec="seconds"), "by": st.session_state.username, "diagnosis_id": st.session_state.current_diagnosis_uuid, "vehicle": vehicle, "symptom": symptom, "timing": timing, "warning_lights": warnings, "fault_codes": [{"code": c, "description": FAULT_TREES[c]["name"] if c in FAULT_TREES else "Generic", "possible_causes": FAULT_TREES[c]["causes"] if c in FAULT_TREES else ["Unknown"], "tests": [t["name"] for t in FAULT_TREES[c]["tests"]] if c in FAULT_TREES else [], "cost": cost_for(c)} for c in codes], "technician_notes": notes, "status": status, "evidence": db_ev, "disclaimer": "Evidence-based. Not a substitute for manufacturer diagnostics."}
                st.session_state.report = report
                conn.execute("UPDATE diagnoses SET vin=?, vehicle=?, symptom=?, codes=?, date=?, status=?, evidence=?, report_json=?, customer_id=?, vehicle_id=?, created_by=? WHERE diagnosis_uuid=?", (sel_v3["vin"].upper() if sel_v3["vin"] else "", f"{sel_v3['make']} {sel_v3['model']} {sel_v3['engine_code']}", symptom, ", ".join(codes), datetime.now().strftime("%Y-%m-%d %H:%M"), status, json.dumps(db_ev), json.dumps(report, ensure_ascii=False), sel_v3["customer_id"], sel_v3["id"], st.session_state.username, st.session_state.current_diagnosis_uuid)); conn.commit(); log_audit(st.session_state.username, f"Generated report Diag {st.session_state.current_diagnosis_uuid[:8]}"); st.success("Report saved - Evidence verified from DB.")

if st.session_state.current_page == "2. OBD-II Library":
    st.header("OBD-II Library")
    search = st.text_input("Search code", placeholder="P0299...")
    for code, tree in FAULT_TREES.items():
        if search.lower() in (code + tree["name"]).lower():
            with st.expander(f"{code} - {tree['name']}", expanded=True):
                st.warning(tree["warning"])
                for c in tree["causes"]: st.write(f"- {c}")
                for t in tree["tests"]: st.write(f"- {t['name']} - {t['expected']}")

if st.session_state.current_page == "3. Live OBD Connection":
    st.header("Live OBD Connection")
    st.info("On Render cannot connect. Use Windows + ELM327.")
    if not HAS_OBD: st.error("Install: pip install obd pyserial")
    else: st.success("OBD ready.")
    port_input = st.text_input("COM Port", placeholder="COM5"); baud = st.selectbox("Baudrate", [38400, 9600, 115200])
    c1, c2 = st.columns(2)
    with c1:
        if st.button("CONNECT TO CAR", type="primary"):
            if not HAS_OBD or not port_input: st.error("Install OBD + COM port")
            else:
                try:
                    old = st.session_state.get("_obd_obj")
                    if old:
                        try: old.close()
                        except Exception: pass
                    with st.spinner(f"Connecting {port_input}"):
                        connection = obd.OBD(port_input, baudrate=int(baud), fast=False, timeout=10)
                        if connection.is_connected(): st.session_state._obd_obj = connection; st.session_state.obd_connected = True; st.success(f"CONNECTED {connection.protocol_name()}")
                        else: st.session_state.obd_connected = False; st.error("Not connected")
                except Exception as e: st.session_state.obd_connected = False; st.error(str(e))
    with c2:
        if st.button("DISCONNECT SAFELY"):
            old = st.session_state.get("_obd_obj")
            if old:
                try: old.close()
                except Exception: pass
            st.session_state._obd_obj = None; st.session_state.obd_connected = False; st.success("Disconnected.")
    st.write(f"Status: {'CONNECTED' if st.session_state.obd_connected else 'NOT CONNECTED'}")
    if st.button("READ CODES + LIVE DATA + FREEZE FRAME"):
        if not st.session_state.get("_obd_obj") or not st.session_state.obd_connected: st.warning("Connect first")
        else:
            try:
                connection = st.session_state._obd_obj; dtc = connection.query(obd.commands.GET_DTC); codes_list = []
                if dtc and dtc.value: codes_list = [str(c[0]) if isinstance(c, tuple) else str(c) for c in dtc.value]; st.warning(f"Codes: {', '.join(codes_list)}")
                else: st.success("No codes stored.")
                data = {}
                for label, cmd in [("RPM", obd.commands.RPM), ("Coolant", obd.commands.COOLANT_TEMP), ("Speed", obd.commands.SPEED), ("Short Fuel Trim", obd.commands.SHORT_FUEL_TRIM_1), ("Long Fuel Trim", obd.commands.LONG_FUEL_TRIM_1), ("MAF", obd.commands.MAF), ("Throttle", obd.commands.THROTTLE_POS), ("Voltage", obd.commands.ELM_VOLTAGE)]:
                    try:
                        r = connection.query(cmd); data[label] = str(r.value) if r and r.value is not None else "No data"
                    except Exception: data[label] = "No data"
                st.json(data)
                sel_v = get_selected_vehicle(); vid = sel_v["id"] if sel_v else None; vvin = sel_v["vin"] if sel_v else vin; cid = sel_v["customer_id"] if sel_v else selected_cust_id
                conn.execute("INSERT INTO obd_logs (vin, rpm, coolant, speed, fuel_trim, voltage, codes, date, customer_id, diagnosis_id, vehicle_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (vvin.upper() if vvin else "", data.get("RPM",""), data.get("Coolant",""), data.get("Speed",""), data.get("Short Fuel Trim",""), data.get("Voltage",""), ", ".join(codes_list), datetime.now().isoformat(timespec="minutes"), cid, st.session_state.current_diagnosis_uuid, vid)); conn.commit(); st.success(f"OBD log saved - Diag {st.session_state.current_diagnosis_uuid[:8]}")
            except Exception as e: st.error(str(e))
    st.divider(); st.subheader("Clear Codes - Confirmation")
    st.session_state.clear_confirm = st.checkbox("I confirm: Repair done, I have authorization.", value=st.session_state.get("clear_confirm", False)) if "clear_confirm" in st.session_state else st.checkbox("I confirm: Repair done, I have authorization.", value=False)
    if st.button("CLEAR CODES FROM CAR"):
        if not st.session_state.clear_confirm: st.error("Tick confirmation.")
        elif not st.session_state.get("_obd_obj") or not st.session_state.obd_connected: st.warning("Connect first")
        else:
            try: result = st.session_state._obd_obj.query(obd.commands.CLEAR_DTC); st.success(f"Clear sent: {result.value if result else 'No response'}"); log_audit(st.session_state.username, "Cleared DTCs")
            except Exception as e: st.error(str(e))
    st.subheader("OBD Logs - Secured")
    obd_rows = secure_fetch("obd_logs", "id, vin, rpm, coolant, speed, fuel_trim, voltage, codes, date, customer_id, diagnosis_id")
    if obd_rows: st.dataframe(pd.DataFrame(obd_rows, columns=["ID", "VIN", "RPM", "Coolant", "Speed", "Fuel Trim", "Voltage", "Codes", "Date", "CustID", "DiagID"]), use_container_width=True)
    else: st.info("No OBD logs.")

if st.session_state.current_page == "4. Live Data CSV":
    st.header("Live Data Analysis - CSV")
    uploaded = st.file_uploader("Upload CSV", type=["csv"])
    if uploaded:
        try:
            df = pd.read_csv(uploaded); st.dataframe(df.head(300), use_container_width=True)
            numeric_columns = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
            if numeric_columns:
                selected = st.multiselect("Select sensors", numeric_columns, default=numeric_columns[:5])
                for column in selected:
                    values = pd.to_numeric(df[column], errors="coerce").dropna()
                    if len(values): st.write(f"**{column}** - Min {values.min():.2f} Max {values.max():.2f} Avg {values.mean():.2f}")
                if selected:
                    chart_column = st.selectbox("Plot sensor", selected); st.line_chart(pd.to_numeric(df[chart_column], errors="coerce").dropna())
        except Exception as e: st.error(str(e))

if st.session_state.current_page == "5. Guided Tests + DPF Gate":
    st.header("Guided Tests + DPF Safety Gate")
    st.error("DPF GATE - Regen ONLY after ALL checked + OEM procedure.")
    sel_v = get_selected_vehicle(); vid = sel_v["id"] if sel_v else None; vvin = sel_v["vin"] if sel_v else vin; cid = sel_v["customer_id"] if sel_v else selected_cust_id
    dpf_items = ["Soot load checked", "Diff pressure sensor checked", "Oil dilution / level checked", "No other faults fixed first", "Coolant + engine conditions meet OEM", "OEM procedure for THIS engine read", "Safe location, brake on, technician present"]
    dpf_gate = {}
    for item in dpf_items: dpf_gate[item] = st.checkbox(item, key="dpf_" + item)
    if st.button("SAVE DPF GATE RECORD - Permanent"):
        for item, checked in dpf_gate.items():
            conn.execute("INSERT INTO dpf_gates (check_name, checked, date, customer_id, diagnosis_id, vehicle_id, vin) VALUES (?,?,?,?,?,?,?)", (item, 1 if checked else 0, datetime.now().isoformat(timespec="minutes"), cid, st.session_state.current_diagnosis_uuid, vid, vvin.upper() if vvin else ""))
        conn.commit(); log_audit(st.session_state.username, f"Saved DPF Gate Diag {st.session_state.current_diagnosis_uuid[:8]}"); st.success("DPF Gate saved.")
    if all(dpf_gate.values()): st.success("Gate PASSED - Follow OEM only.")
    else: st.warning(f"Gate NOT passed ({sum(dpf_gate.values())}/{len(dpf_gate)}). Do NOT regen.")
    st.subheader("DPF Gate History")
    gate_rows = secure_fetch("dpf_gates", "id, check_name, checked, date, customer_id, diagnosis_id, vehicle_id, vin")
    if gate_rows: st.dataframe(pd.DataFrame(gate_rows, columns=["ID", "Check", "Checked", "Date", "CustID", "DiagID", "VehicleID", "VIN"]).head(50), use_container_width=True)

if st.session_state.current_page == "6. Wiring Tests + Evidence":
    st.header("Wiring Tests + Evidence")
    component = st.selectbox("Component", ["MAF sensor", "MAP sensor", "Coolant sensor", "Crank sensor", "Cam sensor", "O2 sensor", "Injector", "Coil", "Wheel speed", "Alternator", "Turbo actuator", "DPF pressure sensor", "Other"])
    circuit = st.selectbox("Circuit", ["Power / reference", "Ground", "Signal", "Heater", "CAN", "Continuity"])
    instrument = st.selectbox("Instrument", ["Multimeter", "Oscilloscope", "Current clamp", "Scan tool", "Other"])
    expected = st.text_input("Expected value from OEM manual for THIS engine code"); measured = st.text_input("Measured value"); result = st.selectbox("Result", ["Not tested", "Pass", "Fail", "Inconclusive"]); test_notes = st.text_area("Notes")
    if st.button("SAVE TEST - Linked"):
        sel_v = get_selected_vehicle(); vid = sel_v["id"] if sel_v else None; cid = sel_v["customer_id"] if sel_v else selected_cust_id
        conn.execute("INSERT INTO tests (component, circuit, instrument, expected, measured, result, notes, time, customer_id, diagnosis_id, vehicle_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (component, circuit, instrument, expected, measured, result, test_notes, datetime.now().isoformat(timespec="minutes"), cid, st.session_state.current_diagnosis_uuid, vid)); conn.commit(); st.success(f"Test saved - Diag {st.session_state.current_diagnosis_uuid[:8]} Vehicle {vid}")
    st.subheader("Wiring Tests")
    test_rows = secure_fetch("tests", "id, component, circuit, instrument, expected, measured, result, time, customer_id, diagnosis_id, vehicle_id")
    if test_rows: st.dataframe(pd.DataFrame(test_rows, columns=["ID", "Component", "Circuit", "Instrument", "Expected", "Measured", "Result", "Time", "CustID", "DiagID", "VehicleID"]), use_container_width=True)

if st.session_state.current_page == "7. Service Planner":
    st.header("Service Planner")
    sel_v = get_selected_vehicle(); cur_mileage = sel_v["mileage"] if sel_v else mileage
    interval = st.number_input("Service interval (km)", min_value=1000, max_value=50000, value=10000, step=1000)
    last_service = st.number_input("Mileage at last service", min_value=0, max_value=2000000, value=max(0, int(cur_mileage) - int(interval)), step=500)
    next_service = last_service + interval; remaining = next_service - int(cur_mileage)
    c1, c2, c3 = st.columns(3); c1.metric("Next service", f"{next_service:,} km"); c2.metric("Remaining", f"{remaining:,} km"); c3.metric("Status", "DUE / OVERDUE" if remaining <= 0 else "UPCOMING")
    for item in ["Engine oil/filter", "Air filter", "Cabin filter", "Brake fluid", "Coolant", "Brake pads/discs", "Tyres/pressure", "Drive belts", "Battery/charging", "Transmission", "Timing belt/chain", "DPF/AdBlue"]:
        st.checkbox(item, key="maint_" + item)

if st.session_state.current_page == "8. ECU Support":
    st.header("ECU Support - Preparation Only")
    for item in ["Identify ECU part number", "Record ECU software ID", "Save pre-repair scan", "Test battery/charging", "Obtain OEM programming procedure", "Use authorized files/equipment", "Confirm authorization/ownership", "Back up config", "Follow recovery instructions", "Post-programming scan"]:
        st.checkbox(item, key="ecu_" + item)
    job_number = st.text_input("Job number"); technician = st.text_input("Technician"); job_cost = st.number_input("Job cost (EUR)", min_value=0, value=0)
    customer_concern = st.text_area("Customer complaint"); repairs = st.text_area("Repair performed"); verification = st.text_area("Post-repair verification")
    if st.button("SAVE WORKSHOP RECORD - Linked"):
        sel_v = get_selected_vehicle(); vid = sel_v["id"] if sel_v else None; cid = sel_v["customer_id"] if sel_v else selected_cust_id
        conn.execute("INSERT INTO jobs (job_number, technician, concern, repairs, verification, date, cost, customer_id, diagnosis_id, vehicle_id) VALUES (?,?,?,?,?,?,?,?,?,?)", (job_number, technician, customer_concern, repairs, verification, datetime.now().isoformat(timespec="minutes"), float(job_cost), cid, st.session_state.current_diagnosis_uuid, vid)); conn.commit(); st.success("Job saved.")
    st.subheader("Jobs")
    job_rows = secure_fetch("jobs", "id, job_number, technician, concern, repairs, verification, date, cost, customer_id, diagnosis_id")
    if job_rows: st.dataframe(pd.DataFrame(job_rows, columns=["ID", "Job", "Tech", "Concern", "Repairs", "Verification", "Date", "Cost", "CustID", "DiagID"]), use_container_width=True)

if st.session_state.current_page == "9. Customers & Database":
    st.header("Customers & Vehicles - Secured by Role")
    try:
        st.subheader("Customers")
        cust_df = pd.DataFrame(secure_fetch("customers", "id, name, phone"), columns=["ID", "Name", "Phone"]); st.dataframe(cust_df, use_container_width=True)
        st.subheader("Vehicles")
        veh_df = pd.DataFrame(secure_fetch("vehicles", "id, customer_id, make, model, engine_code, ecu_id, vin"), columns=["ID", "CustID", "Make", "Model", "Engine Code", "ECU", "VIN"]); st.dataframe(veh_df, use_container_width=True)
        st.subheader("Diagnoses")
        diag_df = pd.DataFrame(secure_fetch("diagnoses", "id, date, vin, vehicle, symptom, codes, status"), columns=["ID", "Date", "VIN", "Vehicle", "Symptom", "Codes", "Status"]); st.dataframe(diag_df, use_container_width=True)
    except Exception as e: st.error(str(e))

if st.session_state.current_page == "10. Reports":
    st.header("Professional Reports - Ownership Checked")
    if st.session_state.report:
        rep = st.session_state.report
        if is_customer() and rep.get("vehicle", {}).get("customer_id") != st.session_state.user_customer_id: st.error("Access denied - Report not yours.")
        else:
            st.write(f"**Status: {rep.get('status','')} - Diagnosis: {rep.get('diagnosis_id','')}**")
            st.download_button("DOWNLOAD JSON REPORT", json.dumps(rep, indent=4, ensure_ascii=False), file_name=f"garam_{rep.get('diagnosis_id','')}.json", mime="application/json")
            if HAS_PDF:
                try: st.download_button("DOWNLOAD PDF REPORT", make_pdf(rep), file_name=f"garam_{rep.get('diagnosis_id','')}.pdf", mime="application/pdf")
                except Exception as e: st.warning(f"PDF failed: {e}")
            # ===== V53 WHATSAPP =====
            st.divider()
            st.subheader("📱 V53 - Invia su WhatsApp - 1 Click")
            st.write("TEXA non lo fa. GARAM si. Invia diagnosi al cliente in 1 secondo.")
            cust_phone_for_wa = ""
            if rep.get("vehicle", {}).get("customer_id"):
                crow = conn.execute("SELECT phone FROM customers WHERE id=?", (rep["vehicle"]["customer_id"],)).fetchone()
                if crow: cust_phone_for_wa = crow[0] or ""
            wa_phone = st.text_input("Numero WhatsApp cliente - Es: +39 333 1234567", value=cust_phone_for_wa, key=f"wa_phone_{rep.get('diagnosis_id','')}")
            wa_msg = make_whatsapp_message(rep)
            st.text_area("Messaggio WhatsApp - Anteprima", value=wa_msg, height=180, key=f"wa_msg_{rep.get('diagnosis_id','')}")
            if wa_phone:
                wa_url = whatsapp_link(wa_phone, wa_msg)
                st.markdown(f"""<a href="{wa_url}" target="_blank" style="display:block; background:#25D366; color:white; text-align:center; padding:16px; border-radius:12px; font-weight:800; font-size:18px; text-decoration:none;">📱 INVIA SU WHATSAPP - {wa_phone}</a>""", unsafe_allow_html=True)
                st.caption("Clicca -> Si apre WhatsApp -> Premi Invia -> Il cliente riceve diagnosi subito.")
            else:
                st.warning("Inserisci numero WhatsApp del cliente per inviare.")
    else: st.info("Run Diagnosis + Generate Report. Need 3+ evidence in DB.")
    st.subheader("History - Secured")
    hist = secure_fetch("diagnoses", "id, date, vin, vehicle, symptom, codes, status, diagnosis_uuid")
    if hist:
        st.dataframe(pd.DataFrame(hist, columns=["ID", "Date", "VIN", "Vehicle", "Symptom", "Codes", "Status", "UUID"]), use_container_width=True)
        sel_id = st.selectbox("Select Past Diagnosis to Load", [f"{h[0]} - {h[3]} - {h[5]}" for h in hist])
        if st.button("LOAD SELECTED REPORT - Ownership Checked"):
            did = int(sel_id.split(" - ")[0])
            if not check_ownership("diagnoses", did): st.error("Access denied - Not your diagnosis.")
            else:
                row = conn.execute("SELECT report_json FROM diagnoses WHERE id=?", (did,)).fetchone()
                if row and row[0]: st.session_state.report = json.loads(row[0]); st.success("Report loaded - Download PDF above."); st.rerun()
                else: st.info("No report JSON for this diagnosis.")

if st.session_state.current_page == "ADMIN - Users & Backups":
    if not is_admin(): st.error("Access denied - Admin only."); log_audit(st.session_state.username, "Tried ADMIN - DENIED"); st.stop()
    st.header("ADMIN - Users, Backups, Audit - V53 Backup Token System")
    st.warning("RENDER WARNING: Disk is ephemeral. Backup Token proves you created backup.")
    st.subheader("Create User - Hashed PBKDF2 600k")
    nu = st.text_input("New Username"); npw = st.text_input("New Password - min 8 chars", type="password"); nrole = st.selectbox("Role", ["mechanic", "customer", "admin"])
    cust_rows2 = conn.execute("SELECT id, name FROM customers ORDER BY id DESC").fetchall(); cust_map = {f"{r[0]} - {r[1]}": r[0] for r in cust_rows2}; n_cust = None
    if nrole == "customer":
        if cust_map: sel = st.selectbox("Link to Customer - REQUIRED", list(cust_map.keys())); n_cust = cust_map[sel]
        else: st.warning("Create Customer first.")
    if st.button("CREATE USER", type="primary"):
        if not nu or len(npw) < 8: st.error("Username + min 8 chars.")
        elif nrole == "customer" and n_cust is None: st.error("Customer must be linked.")
        else:
            try: conn.execute("INSERT INTO users (username, password_hash, role, customer_id, created) VALUES (?,?,?,?,?)", (nu.strip(), hash_password(npw), nrole, n_cust, datetime.now().isoformat(timespec="seconds"))); conn.commit(); log_audit(st.session_state.username, f"Created user {nu} as {nrole}"); st.success(f"User {nu} created as {nrole} - Hashed.")
            except Exception as e: st.error(f"Failed - Username may exist: {e}")
    st.subheader("Existing Users - Passwords NEVER shown")
    try: st.dataframe(pd.read_sql("SELECT id, username, role, customer_id, created FROM users ORDER BY id DESC", conn), use_container_width=True)
    except Exception: pass
    st.subheader("Reset Password - Admin Only - Also Clears Lockout")
    all_users = [r[0] for r in conn.execute("SELECT username FROM users").fetchall()]
    if all_users:
        ru = st.selectbox("User to reset", all_users); rpw = st.text_input("New Password - min 8 chars", type="password")
        if st.button("RESET PASSWORD + CLEAR LOCKOUT"):
            if len(rpw) < 8: st.error("Min 8 chars.")
            else: conn.execute("UPDATE users SET password_hash=? WHERE username=?", (hash_password(rpw), ru)); conn.execute("DELETE FROM login_attempts WHERE username=?", (ru,)); conn.commit(); log_audit(st.session_state.username, f"Reset password + lockout for {ru}"); st.success(f"Password reset + lockout cleared for {ru}.")
    st.divider()
    st.subheader("Backup - Token System")
    st.write("Step 1: CREATE BACKUP -> Token like BK-XXXXXX. Step 2: DOWNLOAD - Save file + Token. Step 3: To Clear, type Token.")
    if st.button("CREATE BACKUP + GENERATE TOKEN"):
        try:
            token = "BK-" + secrets.token_hex(4).upper()
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db"); tmp.close()
            dest = sqlite3.connect(tmp.name); conn.backup(dest); dest.close()
            with open(tmp.name, "rb") as f: data = f.read()
            os.unlink(tmp.name)
            conn.execute("INSERT INTO backups (token, created_by, created_at, size_bytes, note) VALUES (?,?,?,?,?)", (token, st.session_state.username, datetime.now().isoformat(timespec="seconds"), len(data), f"Backup for V{VERSION}")); conn.commit()
            st.session_state.last_backup_token = token
            log_audit(st.session_state.username, f"Created backup Token {token}")
            st.success(f"BACKUP TOKEN: {token} - WRITE IT DOWN!")
            st.download_button("DOWNLOAD BACKUP FILE - Save it + Token", data, file_name=f"garam_backup_{token}_{datetime.now().strftime('%Y%m%d_%H%M')}.db", mime="application/octet-stream")
            st.write(f"**Your Token: {token}**")
        except Exception as e: st.error(f"Backup failed: {e}")
    st.subheader("Backup History")
    try: st.dataframe(pd.read_sql("SELECT id, token, created_by, created_at, size_bytes FROM backups ORDER BY id DESC LIMIT 20", conn), use_container_width=True)
    except Exception: pass
    st.subheader("Audit Log")
    try: st.dataframe(pd.read_sql("SELECT * FROM audit ORDER BY id DESC LIMIT 100", conn), use_container_width=True)
    except Exception: pass
    st.divider()
    st.subheader("Clear All - ADMIN ONLY - Token Required")
    st.error("To Clear: 1) Create Backup + Get Token  2) Tick 'I downloaded backup'  3) Type Token EXACTLY  4) Type DELETE")
    backup_confirm = st.checkbox("I confirm: I DOWNLOADED backup file and wrote down Token.", value=False)
    token_input = st.text_input("Enter Backup Token - e.g. BK-XXXXXX", placeholder="BK-")
    confirm_text = st.text_input("Type DELETE to enable clear-all", placeholder="DELETE")
    if st.button("Clear All Database - ADMIN ONLY - Token Required"):
        token_row = conn.execute("SELECT token FROM backups WHERE token=?", (token_input.strip(),)).fetchone() if token_input.strip() else None
        if not token_row: st.error("BLOCKED: Invalid Backup Token.")
        elif not backup_confirm: st.error("BLOCKED: Tick backup confirmation.")
        elif confirm_text != "DELETE": st.error("Type DELETE exactly.")
        else:
            conn.execute("DELETE FROM customers"); conn.execute("DELETE FROM vehicles"); conn.execute("DELETE FROM diagnoses"); conn.execute("DELETE FROM tests"); conn.execute("DELETE FROM jobs"); conn.execute("DELETE FROM obd_logs"); conn.execute("DELETE FROM evidence"); conn.execute("DELETE FROM dpf_gates")
            conn.commit(); log_audit(st.session_state.username, f"CLEARED ALL - Token {token_input} verified"); st.success(f"Cleared - Token {token_input} verified."); st.rerun()

st.divider()
st.caption(f"GARAM V{VERSION} - Full UUID + DB Evidence + DB Lockout + Secure Queries + Backup Token + VIN + Italian + Landing + Register + WhatsApp. Preserves existing garam.db - No DROP.")
