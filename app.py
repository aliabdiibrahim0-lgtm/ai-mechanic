import streamlit as st
import pandas as pd
import json
import re
import sqlite3
import os
import tempfile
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

st.set_page_config(page_title="GARAM AI MECHANIC PRO V19.1", page_icon="🔧", layout="wide")
VERSION = "19.1"
DB_FILE = "garam.db"

st.markdown("""
<style>
.stApp { background: #FFFFFF; color: #111111; }
section[data-testid="stSidebar"] { background: #F2F5F9; border-right: 2px solid #1A56DB; }
h1 { color: #1A56DB !important; font-weight: 800 !important; line-height: 1.1 !important; }
h2 { color: #1A56DB !important; font-weight: 700 !important; }
h3 { color: #111111 !important; }
p, li, label, div { color: #111111; line-height: 1.6; }
div[data-testid="stMetric"] { background: #EEF2FF; padding: 14px; border-radius: 12px; border: 1px solid #1A56DB; }
.stButton>button { background: #1A56DB !important; color: white !important; font-weight: 700; padding: 14px 22px; border-radius: 12px; border: none; width: 100%; }
.stButton>button:hover { background: #0F3FA8 !important; }
.stDownloadButton>button { background: #0E9F6E !important; color: white !important; font-weight: 700; padding: 10px 18px; border-radius: 10px; }
@media (min-width: 768px) {
  h1 { font-size: 42px !important; }
  h2 { font-size: 30px !important; }
  p, li, label, div { font-size: 18px !important; }
}
@media (max-width: 767px) {
  h1 { font-size: 28px !important; word-break: keep-all !important; }
  h2 { font-size: 24px !important; }
  p, li, label, div { font-size: 16px !important; }
  div[data-testid="stMetric"] { padding: 10px; }
}
</style>
""", unsafe_allow_html=True)

def safe_pdf_text(s):
    if s is None:
        return ""
    s = str(s)
    for k, v in {"€": "EUR ", "🔴": "[RED]", "🟡": "[YELLOW]", "—": "-", "–": "-", "’": "'", "“": '"', "”": '"'}.items():
        s = s.replace(k, v)
    return s.encode("latin-1", errors="ignore").decode("latin-1")

def get_db():
    conn = sqlite3.connect(DB_FILE, check_same_thread=False)
    conn.execute("CREATE TABLE IF NOT EXISTS customers (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, phone TEXT, created TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS vehicles (id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER, make TEXT, model TEXT, year INTEGER, engine TEXT, fuel TEXT, mileage INTEGER, vin TEXT, engine_code TEXT, ecu_id TEXT, created TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS diagnoses (id INTEGER PRIMARY KEY AUTOINCREMENT, vin TEXT, vehicle TEXT, symptom TEXT, codes TEXT, date TEXT, status TEXT, evidence TEXT, report_json TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS evidence (id INTEGER PRIMARY KEY AUTOINCREMENT, vin TEXT, code TEXT, test_name TEXT, expected TEXT, measured TEXT, verdict TEXT, date TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS tests (id INTEGER PRIMARY KEY AUTOINCREMENT, component TEXT, circuit TEXT, instrument TEXT, expected TEXT, measured TEXT, result TEXT, notes TEXT, time TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, job_number TEXT, technician TEXT, concern TEXT, repairs TEXT, verification TEXT, date TEXT, cost REAL)")
    conn.execute("CREATE TABLE IF NOT EXISTS obd_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, vin TEXT, rpm TEXT, coolant TEXT, speed TEXT, fuel_trim TEXT, voltage TEXT, codes TEXT, date TEXT)")
    conn.commit()
    return conn
conn = get_db()

FAULT_TREES = {
    "P0299": {"name": "Turbo Underboost", "warning": "Do NOT replace turbo on P0299 alone. 70% are leaks / actuator / sensors, not turbo itself.", "causes": ["Boost pipe / intercooler leak", "Turbo actuator / wastegate fault", "MAP / MAF sensor error", "Exhaust restriction", "Turbocharger mechanical fault", "Vacuum supply fault"], "tests": [
        {"name": "Visual boost pipes + intercooler leak check", "expected": "No leak, no oil, no split hose, clamps tight", "method": "Visual + feel + listen for hiss. Smoke test if available.", "pass_means": "Boost leak UNLIKELY", "fail_means": "Boost leak SUPPORTED - repair leak first, retest"},
        {"name": "Boost pressure - Requested vs Actual at 2500 RPM under load", "expected": "Actual within 0.2 bar of requested. Example: Requested 1.4 bar, Actual 1.2-1.6 bar", "method": "Scan tool: Requested Boost vs Actual Boost. Record both numbers.", "pass_means": "Boost delivering - turbo + actuator likely OK", "fail_means": "Underboost CONFIRMED - go to next tests"},
        {"name": "Turbo actuator / wastegate movement", "expected": "Actuator rod moves smoothly full travel, no sticking", "method": "Ignition ON/OFF cycle, or actuator test with scan tool.", "pass_means": "Actuator OK", "fail_means": "Actuator / wastegate SUPPORTED"},
        {"name": "MAP sensor - Key ON Engine OFF", "expected": "MAP approx local barometric, e.g. 950-1050 mbar", "method": "Scan tool: MAP at KOEO.", "pass_means": "MAP plausible", "fail_means": "MAP error SUPPORTED"},
        {"name": "MAF at idle + 2500 RPM", "expected": "MAF rises smoothly with RPM. Compare to OEM spec for engine size.", "method": "Scan tool MAF.", "pass_means": "MAF plausible", "fail_means": "MAF error SUPPORTED"},
        {"name": "Exhaust back-pressure / DPF restriction", "expected": "No high back-pressure, DPF soot not critical, no P2002", "method": "Check DPF soot, diff pressure. Use DPF Gate.", "pass_means": "Exhaust restriction UNLIKELY", "fail_means": "Exhaust restriction SUPPORTED"},
    ]},
    "P0300": {"name": "Random Misfire", "warning": "Do NOT replace all coils/plugs. Find WHICH cylinder first.", "causes": ["Ignition - coil/plug", "Fuel - injector / pressure", "Vacuum leak", "Compression / mechanical", "Sensor - MAF / O2"], "tests": [
        {"name": "Misfire counter per cylinder", "expected": "Identify 1-2 cylinders with high counts, others near 0", "method": "Scan tool misfire counters.", "pass_means": "If all equal, suspect fuel / vacuum / sensor, not 1 coil", "fail_means": "Specific cylinder SUPPORTED"},
        {"name": "Swap test - Coil + Plug from bad cylinder to good cylinder", "expected": "Misfire moves with swapped part = that part faulty. Stays = not that part.", "method": "Swap, clear, drive, recheck counters. Gold test.", "pass_means": "If stays, coil/plug ruled OUT", "fail_means": "If moves, coil/plug SUPPORTED"},
        {"name": "Fuel pressure + Fuel trims", "expected": "Fuel pressure within OEM spec. Trims within +-10%", "method": "Scan tool trims + pressure gauge.", "pass_means": "Fuel plausible", "fail_means": "Fuel fault SUPPORTED"},
        {"name": "Vacuum leak - Smoke test", "expected": "No smoke leak from intake, PCV, brake booster", "method": "Approved smoke test.", "pass_means": "Vacuum leak UNLIKELY", "fail_means": "Vacuum leak SUPPORTED"},
        {"name": "Compression test on misfiring cylinder", "expected": "Within OEM spec, within 10-15% of others", "method": "Compression gauge, warm, throttle open.", "pass_means": "Mechanical OK", "fail_means": "Mechanical SUPPORTED - do leak-down"},
    ]},
    "P0171": {"name": "System Too Lean Bank 1", "warning": "Lean does NOT mean replace O2 sensor. Lean = too much air or too little fuel.", "causes": ["Vacuum / unmetered air leak", "Low fuel pressure", "MAF under-reading", "PCV leak", "Exhaust leak before O2"], "tests": [
        {"name": "Fuel trims at idle vs 2500 RPM", "expected": "Record STFT + LTFT at idle and 2500. If improves at 2500, suspect vacuum leak. If same, suspect fuel / MAF.", "method": "Scan tool live data.", "pass_means": "Pattern tells cause", "fail_means": "High positive trims CONFIRM lean"},
        {"name": "Smoke test intake + PCV + brake booster", "expected": "No smoke leak", "method": "Approved smoke test.", "pass_means": "Vacuum leak UNLIKELY", "fail_means": "Vacuum leak SUPPORTED"},
        {"name": "Fuel pressure test", "expected": "Within OEM spec for this engine code. Record bar.", "method": "Gauge or scan tool rail pressure.", "pass_means": "Fuel pressure OK", "fail_means": "Low fuel pressure SUPPORTED"},
        {"name": "MAF reading vs expected", "expected": "MAF at idle plausible for engine size.", "method": "Scan tool MAF at idle + 2500.", "pass_means": "MAF plausible", "fail_means": "MAF under-reading SUPPORTED"},
    ]},
    "P0420": {"name": "Catalyst Efficiency Below Threshold", "warning": "P0420 alone NEVER proves catalyst is bad. Fix misfire / lean / rich first.", "causes": ["Catalyst deterioration - LAST conclusion", "Exhaust leak", "O2 sensor slow / faulty", "Misfire / fuel fault causing damage"], "tests": [
        {"name": "Check for other codes first - P0300, P0171, P0172", "expected": "No other codes. If other codes exist, fix those FIRST.", "method": "Full scan all modules.", "pass_means": "No other faults - catalyst test valid", "fail_means": "Other faults SUPPORTED as root cause"},
        {"name": "O2 waveform - Sensor 1 vs Sensor 2", "expected": "Sensor 1 switches fast. Sensor 2 should be steady/slow if catalyst working. If Sensor 2 mirrors Sensor 1, catalyst not working.", "method": "Oscilloscope or scan tool graph at 2500 RPM.", "pass_means": "Catalyst working - O2 fault more likely", "fail_means": "Catalyst efficiency SUPPORTED - only after other tests pass"},
        {"name": "Exhaust leak check before catalyst", "expected": "No leak, no ticking, no soot marks", "method": "Visual + listen cold start.", "pass_means": "Exhaust leak UNLIKELY", "fail_means": "Exhaust leak SUPPORTED"},
    ]},
    "P2002": {"name": "DPF Efficiency Below Threshold", "warning": "DO NOT force regen until DPF Gate passed. Regen with oil dilution / sensor fault can damage engine.", "causes": ["DPF soot overload", "DPF diff pressure sensor fault", "Temp sensor fault", "Short-trip pattern", "Oil dilution"], "tests": [
        {"name": "DPF Safety Gate - 7 checks", "expected": "All 7 Gate checks passed - see Guided Tests", "method": "Gate checklist.", "pass_means": "Gate passed - may consider OEM procedure only", "fail_means": "Gate NOT passed - DO NOT regen"},
        {"name": "Soot load + Differential pressure", "expected": "Record soot grams + diff pressure mbar at idle and 2500. Compare to OEM limit.", "method": "Scan tool DPF data.", "pass_means": "Soot within limit - sensor more likely", "fail_means": "Soot high SUPPORTED"},
        {"name": "Oil level + Oil dilution check", "expected": "Oil NOT rising, no diesel smell, not overfilled", "method": "Dipstick + smell + level history.", "pass_means": "Oil dilution UNLIKELY", "fail_means": "Oil dilution SUPPORTED - change oil, do NOT regen until fixed"},
        {"name": "DPF temp sensors - pre and post", "expected": "Temps rise plausibly, sensors agree at cold soak", "method": "Scan tool DPF temps cold + warm.", "pass_means": "Sensors plausible", "fail_means": "Temp sensor fault SUPPORTED"},
    ]},
}
COSTS = {"P0299": (250, 900), "P0300": (100, 500), "P0171": (80, 300), "P0420": (400, 1200), "P2002": (200, 900), "P0301": (80, 300), "P0401": (150, 500), "P0562": (80, 350), "P0087": (200, 700)}
def cost_for(code):
    if code in COSTS:
        lo, hi = COSTS[code]
        return f"EUR {lo} - EUR {hi} (estimate, depends on test result)"
    return "Cost: Depends on test result - do not quote until tests done"
def make_pdf(report):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, safe_pdf_text("GARAM AI MECHANIC"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 8, safe_pdf_text(f"PROFESSIONAL REPORT - v{VERSION}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, safe_pdf_text(f"Generated: {report['generated']}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, safe_pdf_text(f"Vehicle: {report['vehicle']}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, safe_pdf_text(f"Symptom: {report['symptom']}"), new_x="LMARGIN", new_y="NEXT")
    pdf.multi_cell(0, 8, safe_pdf_text(f"Status: {report.get('status','')}"))
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 10, safe_pdf_text("Evidence - Tests Done"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    for e in report.get("evidence", []):
        pdf.multi_cell(0, 6, safe_pdf_text(f"{e['code']} - {e['test_name']} - Measured: {e['measured']} - Verdict: {e['verdict']}"))
    pdf.ln(4)
    pdf.multi_cell(0, 6, safe_pdf_text(f"Notes: {report['technician_notes']}\n\n{report['disclaimer']}"))
    return bytes(pdf.output())

if "report" not in st.session_state:
    st.session_state.report = None
if "evidence" not in st.session_state:
    st.session_state.evidence = []
if "obd_connected" not in st.session_state:
    st.session_state.obd_connected = False
if "clear_confirm" not in st.session_state:
    st.session_state.clear_confirm = False
if "started" not in st.session_state:
    st.session_state.started = False
if "current_page" not in st.session_state:
    st.session_state.current_page = "HOME"

def validate_vin(vin):
    vin = vin.strip().upper()
    if not vin:
        return None, "No VIN supplied."
    if not re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", vin):
        return False, "VIN invalid. 17 chars, excludes I, O, Q."
    return True, "VIN format accepted."

# ===== SIDEBAR - FIXED V19.1 - ONLY ONE ELSE =====
st.sidebar.title("GARAM AI MECHANIC")
st.sidebar.caption(f"PRO V{VERSION} - White + Blue")

make = "Unknown"
model = ""
year = 2018
engine = ""
engine_code = ""
ecu_id = ""
fuel = "Unknown"
mileage = 120000
vin = ""
selected_cust_id = None
selected_cust_name = "Walk-in"
if "vehicle_data" in st.session_state:
    vd = st.session_state.vehicle_data
    make = vd.get("make", make)
    model = vd.get("model", model)
    year = vd.get("year", year)
    engine = vd.get("engine", engine)
    engine_code = vd.get("engine_code", engine_code)
    ecu_id = vd.get("ecu_id", ecu_id)
    fuel = vd.get("fuel", fuel)
    mileage = vd.get("mileage", mileage)
    vin = vd.get("vin", vin)
    selected_cust_id = st.session_state.get("selected_cust_id")
    selected_cust_name = st.session_state.get("selected_cust_name", "Walk-in")

if st.session_state.current_page == "HOME":
    st.sidebar.info("Welcome to GARAM. Click START DIAGNOSIS on the main screen to begin.")
    st.sidebar.write("No account needed. Works on phone + laptop.")
else:
    page_choice = st.sidebar.radio("CHOOSE SECTION", ["1. Diagnosis - Fault Tree", "2. OBD-II Library", "3. Live OBD Connection", "4. Live Data CSV", "5. Guided Tests + DPF Gate", "6. Wiring Tests + Evidence", "7. Service Planner", "8. ECU Support", "9. Customers & Database", "10. Reports", "HOME - Back to Start"], index=0)
    if page_choice == "HOME - Back to Start":
        st.session_state.current_page = "HOME"
        st.rerun()
    else:
        st.session_state.current_page = page_choice
    st.sidebar.divider()
    st.sidebar.subheader("Customer")
    new_cust_name = st.sidebar.text_input("New customer name")
    new_cust_phone = st.sidebar.text_input("New customer phone")
    if st.sidebar.button("Save New Customer"):
        if new_cust_name:
            conn.execute("INSERT INTO customers (name, phone, created) VALUES (?,?,?)", (new_cust_name, new_cust_phone, datetime.now().isoformat(timespec="minutes")))
            conn.commit()
            st.sidebar.success(f"Saved {new_cust_name}")
            st.rerun()
        else:
            st.sidebar.warning("Enter name first")
    cust_rows = conn.execute("SELECT id, name, phone FROM customers ORDER BY id DESC").fetchall()
    cust_options = ["Walk-in"] + [f"{r[0]} - {r[1]} ({r[2]})" for r in cust_rows]
    selected_cust = st.sidebar.selectbox("Select Customer", cust_options)
    if selected_cust != "Walk-in":
        try:
            selected_cust_id = int(selected_cust.split(" - ")[0])
            selected_cust_name = selected_cust
        except Exception:
            pass
    st.session_state.selected_cust_id = selected_cust_id
    st.session_state.selected_cust_name = selected_cust_name
    st.sidebar.subheader("Vehicle Identification")
    make = st.sidebar.selectbox("Manufacturer", ["Unknown", "Toyota", "Ford", "Volkswagen", "BMW", "Mercedes-Benz", "Honda", "Hyundai", "Kia", "Nissan", "Renault", "Peugeot", "Fiat", "Opel", "Audi", "Volvo", "Other"])
    model = st.sidebar.text_input("Model")
    year = st.sidebar.number_input("Model year", min_value=1950, max_value=date.today().year + 1, value=2018)
    engine = st.sidebar.text_input("Engine / displacement")
    engine_code = st.sidebar.text_input("Engine Code - e.g. OM651, N47 - CRITICAL for specs")
    ecu_id = st.sidebar.text_input("ECU ID / Part Number")
    fuel = st.sidebar.selectbox("Fuel type", ["Unknown", "Petrol", "Diesel", "Hybrid", "Electric", "LPG/CNG"])
    mileage = st.sidebar.number_input("Mileage (km)", min_value=0, max_value=2000000, value=120000, step=1000)
    vin = st.sidebar.text_input("VIN (optional)", max_chars=17)
    if vin:
        valid, message = validate_vin(vin)
        if valid:
            st.sidebar.success(message)
        else:
            st.sidebar.warning(message)
    if not engine_code:
        st.sidebar.warning("Enter Engine Code - specs differ by engine.")
    st.session_state.vehicle_data = {"make": make, "model": model, "year": int(year), "engine": engine, "engine_code": engine_code, "ecu_id": ecu_id, "fuel": fuel, "mileage": int(mileage), "vin": vin}
    if st.sidebar.button("Save Vehicle to Database"):
        conn.execute("INSERT INTO vehicles (customer_id, make, model, year, engine, fuel, mileage, vin, engine_code, ecu_id, created) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (selected_cust_id, make, model, int(year), engine, fuel, int(mileage), vin.upper() if vin else "", engine_code, ecu_id, datetime.now().isoformat(timespec="minutes")))
        conn.commit()
        st.sidebar.success(f"Vehicle saved - linked to customer {selected_cust_id}")
    if vin:
        hist = conn.execute("SELECT date, symptom, codes FROM diagnoses WHERE vin=? ORDER BY id DESC LIMIT 5", (vin.upper(),)).fetchall()
        if hist:
            st.sidebar.subheader("History for this VIN")
            for h in hist:
                st.sidebar.caption(f"{h[0]} - {h[1]} - {h[2]}")

# ===== HOME / LANDING PAGE =====
if st.session_state.current_page == "HOME":
    st.title("GARAM AI MECHANIC")
    st.subheader("Professional Workshop Edition - V19.1")
    st.write("**What's wrong with your car?**")
    st.write("We help you find it step by step - with tests, not guessing. No account needed.")
    st.write("**How it works - 3 steps:**")
    st.write("1. Enter your car + OBD code or symptom")
    st.write("2. Do the tests in order - enter what you measured")
    st.write("3. Get a report with evidence - what is SUPPORTED, what is RULED OUT")
    c1, c2, c3 = st.columns(3)
    c1.metric("Fault Trees", "P0299, P0300, P0171, P0420, P2002")
    c2.metric("Evidence Based", "Tests + Measurements")
    c3.metric("Reports", "PDF with Evidence")
    st.divider()
    if st.button("START DIAGNOSIS - Click Here", type="primary"):
        st.session_state.current_page = "1. Diagnosis - Fault Tree"
        st.session_state.started = True
        st.rerun()
    st.write("**Example:** Car shows P0299 Turbo Underboost? Click START, type P0299, and we show you 6 tests - Boost pipes, Boost pressure, Actuator, MAP, MAF, Exhaust - not just 'Replace turbo'.")
    st.write("**For Mechanics:** After START, use the left menu for OBD Library, Live OBD Connection with ELM327, Live Data, Guided Tests, Wiring, Service Planner, ECU, Customers, Reports.")
    st.caption("Advanced diagnostic and workshop-support. Not a substitute for manufacturer-specific diagnostics. Never replace a part on a code alone.")
    st.stop()

# ===== HEADER FOR INSIDE PAGES =====
st.title("GARAM AI MECHANIC")
st.subheader(f"V19.1 - {st.session_state.current_page}")
st.caption("WORKSHOP DIAGNOSTIC MANAGEMENT SYSTEM | Fault Trees + Evidence + Tests")
st.divider()

# ===== 1 DIAGNOSIS =====
if st.session_state.current_page == "1. Diagnosis - Fault Tree":
    st.header("Diagnosis - Fault Tree Engine - Evidence Based")
    st.info("How it works: 1) Enter code 2) Do tests in order 3) Enter MEASURED value 4) System updates SUPPORTED / RULED OUT. No test = No conclusion.")
    st.write("**STEP 1:** Enter car + code below. **STEP 2:** Do tests. **STEP 3:** Generate Report in Reports section.")
    col1, col2 = st.columns(2)
    with col1:
        symptom = st.selectbox("Main problem - What do you feel?", ["Turbo / no power", "Rough idle", "Engine will not start", "Overheating", "Poor acceleration", "Excessive fuel consumption", "Battery / charging warning", "Brake warning", "Transmission slipping", "DPF warning", "Other"])
        timing = st.selectbox("When?", ["All the time", "Cold start", "When warm", "At idle", "Under acceleration", "At cruising speed", "Intermittently"])
    with col2:
        warnings = st.multiselect("Warning lights", ["Check engine", "Oil pressure", "Coolant temperature", "Battery", "ABS", "Airbag", "Transmission", "DPF", "Glow plug", "Other"])
        codes_input = st.text_area("OBD-II fault codes - Try P0299", placeholder="Example: P0299", value="P0299")
    notes = st.text_area("Technician observations", placeholder="Noise, smell, recent repairs...")
    codes = sorted(set(re.findall(r"[PBCU][0-9A-F]{4}", codes_input.upper())))
    if codes:
        for code in codes:
            if code in FAULT_TREES:
                tree = FAULT_TREES[code]
                st.subheader(f"Fault Tree: {code} - {tree['name']}")
                st.warning(tree["warning"])
                st.write("**Possible causes - all UNPROVEN until tests done:**")
                for c in tree["causes"]:
                    st.write(f"- {c} - Status: UNPROVEN")
                st.write("**Tests - Do in order. Enter measured value:**")
                for idx, t in enumerate(tree["tests"]):
                    st.write(f"**{idx+1}. {t['name']}**")
                    st.write(f"Expected: {t['expected']}")
                    st.write(f"How: {t['method']}")
                    measured = st.text_input(f"Measured value - Test {idx+1} - {code}", key=f"meas_{code}_{idx}", placeholder="Example: Requested 1.4 bar, Actual 0.7 bar")
                    verdict = st.selectbox(f"Verdict - Test {idx+1}", ["Not tested yet", "PASS - Within spec", "FAIL - Out of spec", "Inconclusive"], key=f"verdict_{code}_{idx}")
                    if measured and verdict != "Not tested yet":
                        if st.button(f"Save Evidence - {code} Test {idx+1}", key=f"save_{code}_{idx}"):
                            ev = {"code": code, "test_name": t["name"], "expected": t["expected"], "measured": measured, "verdict": verdict, "date": datetime.now().isoformat(timespec="minutes")}
                            st.session_state.evidence.append(ev)
                            conn.execute("INSERT INTO evidence (vin, code, test_name, expected, measured, verdict, date) VALUES (?,?,?,?,?,?,?)", (vin.upper() if vin else "", code, t["name"], t["expected"], measured, verdict, ev["date"]))
                            conn.commit()
                            if verdict.startswith("PASS"):
                                st.success(f"Evidence saved: {verdict} - {t['pass_means']}")
                            elif verdict.startswith("FAIL"):
                                st.success(f"Evidence saved: {verdict} - {t['fail_means']}")
                            else:
                                st.success("Evidence saved: Inconclusive")
                    st.write(f"If PASS: {t['pass_means']}")
                    st.write(f"If FAIL: {t['fail_means']}")
                    st.divider()
            else:
                st.warning(f"{code} - No Fault Tree yet in V19.1. Fault Trees: P0299, P0300, P0171, P0420, P2002. Use OBD Library for generic info.")
    st.subheader("Evidence Summary - This is your diagnosis")
    if st.session_state.evidence:
        st.dataframe(pd.DataFrame(st.session_state.evidence), use_container_width=True)
        passed = sum(1 for e in st.session_state.evidence if e["verdict"].startswith("PASS"))
        failed = sum(1 for e in st.session_state.evidence if e["verdict"].startswith("FAIL"))
        st.metric("Tests Done", f"{len(st.session_state.evidence)} - PASS: {passed} - FAIL: {failed}")
        st.write(f"Evidence Score: {len(st.session_state.evidence)} tests done. 0 tests = 0 proof = NO conclusion.")
    else:
        st.info("No evidence yet. Diagnosis has 0 proof. Do tests above.")
    if warnings and "Oil pressure" in warnings:
        st.error("RED - Oil pressure warning ON - STOP ENGINE - Check oil level/pressure.")
    elif codes or warnings:
        st.warning("YELLOW - GO TO GARAGE SOON - Code alone does NOT prove cause. Tests still required.")
    else:
        st.info("NO URGENT FAULT FOUND IN ENTERED DATA - Does NOT mean safe.")
    if len(st.session_state.evidence) < 3:
        status = "NEEDS VERIFICATION - Evidence incomplete"
    elif len(st.session_state.evidence) < 5:
        status = "PARTIALLY VERIFIED - Review evidence"
    else:
        status = "VERIFIED BY TESTS - Still confirm with OEM spec"
    st.write(f"**Diagnosis Status: {status}**")
    if st.button("GENERATE REPORT WITH EVIDENCE", type="primary"):
        vehicle = {"make": make, "model": model, "year": int(year), "engine": engine, "engine_code": engine_code, "ecu_id": ecu_id, "fuel": fuel, "mileage_km": int(mileage), "VIN": vin or "Not supplied", "customer": selected_cust_name, "customer_id": selected_cust_id}
        report = {"application": "GARAM AI MECHANIC", "version": VERSION, "generated": datetime.now().isoformat(timespec="seconds"), "vehicle": vehicle, "symptom": symptom, "timing": timing, "warning_lights": warnings, "fault_codes": [{"code": c, "description": FAULT_TREES[c]["name"] if c in FAULT_TREES else "Generic", "possible_causes": FAULT_TREES[c]["causes"] if c in FAULT_TREES else ["Unknown"], "tests": [t["name"] for t in FAULT_TREES[c]["tests"]] if c in FAULT_TREES else [], "cost": cost_for(c)} for c in codes], "technician_notes": notes, "recommended_checks": [], "danger": "See above", "status": status, "evidence": st.session_state.evidence, "disclaimer": "Evidence-based support only. Not a substitute for manufacturer diagnostics."}
        st.session_state.report = report
        conn.execute("INSERT INTO diagnoses (vin, vehicle, symptom, codes, date, status, evidence, report_json) VALUES (?,?,?,?,?,?,?,?)", (vin.upper() if vin else "", f"{make} {model} {engine_code}", symptom, ", ".join(codes), datetime.now().strftime("%Y-%m-%d %H:%M"), status, json.dumps(st.session_state.evidence), json.dumps(report, ensure_ascii=False)))
        conn.commit()
        st.success("Report with evidence saved. Go to Reports in left menu to download PDF.")
        if st.button("GO TO REPORTS"):
            st.session_state.current_page = "10. Reports"
            st.rerun()

# ===== 2 OBD LIBRARY =====
if st.session_state.current_page == "2. OBD-II Library":
    st.header("OBD-II Library - Fault Trees")
    st.write("Fault Trees in V19.1: P0299, P0300, P0171, P0420, P2002. Others are generic lookup.")
    search = st.text_input("Search code", placeholder="P0299, P0300...")
    for code, tree in FAULT_TREES.items():
        if search.lower() in (code + tree["name"]).lower():
            with st.expander(f"{code} - {tree['name']} - FAULT TREE", expanded=True):
                st.warning(tree["warning"])
                st.write("**Causes:**")
                for c in tree["causes"]:
                    st.write(f"- {c}")
                st.write("**Tests:**")
                for t in tree["tests"]:
                    st.write(f"- {t['name']} - Expected: {t['expected']}")

# ===== 3 LIVE OBD =====
if st.session_state.current_page == "3. Live OBD Connection":
    st.header("Live OBD Connection - Real Car + Freeze Frame")
    st.info("On Render cannot connect - no car. Use Windows + ELM327. Freeze frame shows conditions when code was set.")
    if not HAS_OBD:
        st.error("Install on Windows: pip install obd pyserial")
    else:
        st.success("OBD library ready.")
    port_input = st.text_input("COM Port", placeholder="COM5")
    baud = st.selectbox("Baudrate", [38400, 9600, 115200])
    c1, c2 = st.columns(2)
    with c1:
        if st.button("CONNECT TO CAR", type="primary"):
            if not HAS_OBD or not port_input:
                st.error("Install OBD + enter COM port")
            else:
                try:
                    old = st.session_state.get("_obd_obj")
                    if old:
                        try:
                            old.close()
                        except Exception:
                            pass
                    with st.spinner(f"Connecting {port_input}... Ignition ON"):
                        connection = obd.OBD(port_input, baudrate=int(baud), fast=False, timeout=10)
                        if connection.is_connected():
                            st.session_state._obd_obj = connection
                            st.session_state.obd_connected = True
                            st.success(f"CONNECTED! Protocol: {connection.protocol_name()}")
                        else:
                            st.session_state.obd_connected = False
                            st.error("Not connected - Check adapter, ignition, Bluetooth, COM, baudrate.")
                except Exception as e:
                    st.session_state.obd_connected = False
                    st.error(f"Failed: {e}")
    with c2:
        if st.button("DISCONNECT SAFELY"):
            old = st.session_state.get("_obd_obj")
            if old:
                try:
                    old.close()
                except Exception:
                    pass
            st.session_state._obd_obj = None
            st.session_state.obd_connected = False
            st.success("Disconnected safely.")
    st.write(f"Status: {'CONNECTED' if st.session_state.obd_connected else 'NOT CONNECTED'}")
    if st.button("READ CODES + LIVE DATA + FREEZE FRAME"):
        if not st.session_state.get("_obd_obj") or not st.session_state.obd_connected:
            st.warning("Connect first")
        else:
            try:
                connection = st.session_state._obd_obj
                dtc = connection.query(obd.commands.GET_DTC)
                codes_list = []
                if dtc and dtc.value:
                    codes_list = [str(c[0]) if isinstance(c, tuple) else str(c) for c in dtc.value]
                    st.warning(f"Codes: {', '.join(codes_list)} - Stored, not confirmed.")
                else:
                    st.success("No codes stored. Does NOT prove fault-free.")
                try:
                    ff = connection.query(obd.commands.FREEZE_DTC)
                    st.write(f"Freeze Frame DTC: {ff.value if ff and ff.value else 'No freeze frame'}")
                except Exception:
                    st.info("Freeze frame not supported by this adapter / vehicle.")
                data = {}
                for label, cmd in [("RPM", obd.commands.RPM), ("Coolant", obd.commands.COOLANT_TEMP), ("Speed", obd.commands.SPEED), ("Short Fuel Trim", obd.commands.SHORT_FUEL_TRIM_1), ("Long Fuel Trim", obd.commands.LONG_FUEL_TRIM_1), ("MAF", obd.commands.MAF), ("Throttle", obd.commands.THROTTLE_POS), ("Voltage", obd.commands.ELM_VOLTAGE)]:
                    try:
                        r = connection.query(cmd)
                        data[label] = str(r.value) if r and r.value is not None else "No data"
                    except Exception:
                        data[label] = "No data"
                st.json(data)
                conn.execute("INSERT INTO obd_logs (vin, rpm, coolant, speed, fuel_trim, voltage, codes, date) VALUES (?,?,?,?,?,?,?,?)", (vin.upper() if vin else "", data.get("RPM", ""), data.get("Coolant", ""), data.get("Speed", ""), data.get("Short Fuel Trim", ""), data.get("Voltage", ""), ", ".join(codes_list), datetime.now().isoformat(timespec="minutes")))
                conn.commit()
                st.success("OBD log saved - use these numbers as Evidence in Diagnosis.")
            except Exception as e:
                st.error(f"Read failed: {e}")
    st.divider()
    st.subheader("Clear Codes - Confirmation Required")
    st.session_state.clear_confirm = st.checkbox("I confirm: Repair done, clearing does not fix fault, I have authorization.", value=st.session_state.clear_confirm)
    if st.button("CLEAR CODES FROM CAR"):
        if not st.session_state.clear_confirm:
            st.error("Tick confirmation first.")
        elif not st.session_state.get("_obd_obj") or not st.session_state.obd_connected:
            st.warning("Connect first")
        else:
            try:
                result = st.session_state._obd_obj.query(obd.commands.CLEAR_DTC)
                st.success(f"Clear sent. Result: {result.value if result else 'No response'} - Rescan to confirm. If codes return, fault remains.")
                st.session_state.clear_confirm = False
            except Exception as e:
                st.error(f"Clear FAILED: {e} - Codes NOT cleared.")
    try:
        st.dataframe(pd.read_sql("SELECT * FROM obd_logs ORDER BY id DESC LIMIT 20", conn), use_container_width=True)
    except Exception:
        pass

# ===== 4 LIVE DATA CSV =====
if st.session_state.current_page == "4. Live Data CSV":
    st.header("Live Data Analysis - CSV + Graphs")
    uploaded = st.file_uploader("Upload live-data CSV", type=["csv"])
    if uploaded:
        try:
            df = pd.read_csv(uploaded)
            st.dataframe(df.head(300), use_container_width=True)
            numeric_columns = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
            if numeric_columns:
                selected = st.multiselect("Select sensors", numeric_columns, default=numeric_columns[:5])
                for column in selected:
                    values = pd.to_numeric(df[column], errors="coerce").dropna()
                    if len(values):
                        st.write(f"**{column}** - Min: {values.min():.2f}, Max: {values.max():.2f}, Avg: {values.mean():.2f}, Latest: {values.iloc[-1]:.2f}")
                if selected:
                    chart_column = st.selectbox("Plot sensor", selected)
                    st.line_chart(pd.to_numeric(df[chart_column], errors="coerce").dropna())
                    if len(selected) >= 2:
                        comp = st.multiselect("Compare sensors - e.g. Requested vs Actual Boost", selected, default=selected[:2])
                        if len(comp) >= 2:
                            st.line_chart(df[comp])
                            st.info("For P0299: Plot Requested Boost vs Actual Boost. If Actual stays low while Requested rises, underboost is real.")
        except Exception as e:
            st.error(f"Could not read CSV: {e}")

# ===== 5 GUIDED TESTS =====
if st.session_state.current_page == "5. Guided Tests + DPF Gate":
    st.header("Guided Tests + DPF Safety Gate")
    st.error("DPF GATE - Regen ONLY after ALL boxes checked AND OEM procedure followed. Never highway drive on symptoms alone.")
    dpf_gate = {}
    for item in ["Soot load checked", "Diff pressure sensor checked - no fault", "Oil dilution / level checked", "No other faults (EGR, injector, turbo, sensor fixed first)", "Coolant + engine conditions meet OEM", "OEM procedure for THIS engine read", "Safe location, brake on, no flammables, technician present"]:
        dpf_gate[item] = st.checkbox(item, key="dpf_gate_" + item)
    if all(dpf_gate.values()):
        st.success("Gate PASSED - Follow OEM only. If OEM says no regen, do not regen.")
    else:
        st.warning(f"Gate NOT passed ({sum(dpf_gate.values())}/{len(dpf_gate)}). Do NOT regen.")
    st.write("Full test lists are in Diagnosis Fault Tree - ordered tests with expected values.")

# ===== 6 WIRING =====
if st.session_state.current_page == "6. Wiring Tests + Evidence":
    st.header("Wiring Tests + Evidence")
    st.warning("No OEM wiring diagrams embedded. Never guess pin numbers. Use OEM diagram for this Engine Code.")
    component = st.selectbox("Component", ["MAF sensor", "MAP sensor", "Coolant sensor", "Crank sensor", "Cam sensor", "O2 sensor", "Injector", "Coil", "Wheel speed", "Alternator", "Turbo actuator", "DPF pressure sensor", "Other"])
    circuit = st.selectbox("Circuit", ["Power / reference", "Ground", "Signal", "Heater", "CAN", "Continuity"])
    instrument = st.selectbox("Instrument", ["Multimeter", "Oscilloscope", "Current clamp", "Scan tool", "Other"])
    expected = st.text_input("Expected value from OEM manual for THIS engine code")
    measured = st.text_input("Measured value - number + unit")
    result = st.selectbox("Result", ["Not tested", "Pass", "Fail", "Inconclusive"])
    test_notes = st.text_area("Technician notes + Photo description")
    if st.button("SAVE TEST + EVIDENCE"):
        conn.execute("INSERT INTO tests (component, circuit, instrument, expected, measured, result, notes, time) VALUES (?,?,?,?,?,?,?,?)", (component, circuit, instrument, expected, measured, result, test_notes, datetime.now().isoformat(timespec="minutes")))
        conn.commit()
        st.success("Test + evidence saved.")
    try:
        st.dataframe(pd.read_sql("SELECT * FROM tests ORDER BY id DESC LIMIT 50", conn), use_container_width=True)
    except Exception:
        pass
    try:
        st.dataframe(pd.read_sql("SELECT * FROM evidence ORDER BY id DESC LIMIT 50", conn), use_container_width=True)
    except Exception:
        pass

# ===== 7 SERVICE =====
if st.session_state.current_page == "7. Service Planner":
    st.header("Service Planner")
    interval = st.number_input("Service interval (km)", min_value=1000, max_value=50000, value=10000, step=1000)
    last_service = st.number_input("Mileage at last service", min_value=0, max_value=2000000, value=max(0, int(mileage) - int(interval)), step=500)
    next_service = last_service + interval
    remaining = next_service - int(mileage)
    c1, c2, c3 = st.columns(3)
    c1.metric("Next service", f"{next_service:,} km")
    c2.metric("Remaining", f"{remaining:,} km")
    c3.metric("Status", "DUE / OVERDUE" if remaining <= 0 else "UPCOMING")
    for item in ["Engine oil/filter", "Air filter", "Cabin filter", "Brake fluid", "Coolant", "Brake pads/discs", "Tyres/pressure", "Drive belts", "Battery/charging", "Transmission", "Timing belt/chain", "DPF/AdBlue - Gate before regen"]:
        st.checkbox(item, key="maint_" + item)

# ===== 8 ECU =====
if st.session_state.current_page == "8. ECU Support":
    st.header("ECU Support - Preparation Only")
    st.info("Does NOT flash, unlock, clone or program ECUs. Flashing requires OEM software + hardware + license.")
    for item in ["Identify ECU part number", "Record ECU software ID", "Save pre-repair scan", "Test battery/charging", "Obtain OEM programming procedure", "Use authorized files/equipment", "Confirm authorization/ownership", "Back up config where supported", "Follow recovery instructions", "Post-programming scan"]:
        st.checkbox(item, key="ecu_" + item)
    st.subheader("Workshop Job + Cost")
    job_number = st.text_input("Job number")
    technician = st.text_input("Technician")
    job_cost = st.number_input("Job cost (EUR)", min_value=0, value=0)
    customer_concern = st.text_area("Customer complaint")
    repairs = st.text_area("Repair performed")
    verification = st.text_area("Post-repair verification - what test proved fix?")
    if st.button("SAVE WORKSHOP RECORD"):
        conn.execute("INSERT INTO jobs (job_number, technician, concern, repairs, verification, date, cost) VALUES (?,?,?,?,?,?,?)", (job_number, technician, customer_concern, repairs, verification, datetime.now().isoformat(timespec="minutes"), float(job_cost)))
        conn.commit()
        st.success("Job saved.")
    try:
        db_jobs = pd.read_sql("SELECT * FROM jobs ORDER BY id DESC LIMIT 50", conn)
        if not db_jobs.empty:
            st.dataframe(db_jobs, use_container_width=True)
            st.metric("Total Revenue", f"EUR {db_jobs['cost'].sum():.2f}")
    except Exception:
        pass

# ===== 9 CUSTOMERS =====
if st.session_state.current_page == "9. Customers & Database":
    st.header("Customers & Vehicles - History + Service Records")
    try:
        st.subheader("Customers")
        st.dataframe(pd.read_sql("SELECT * FROM customers ORDER BY id DESC", conn), use_container_width=True)
        st.subheader("Vehicles - Engine Code + ECU")
        st.dataframe(pd.read_sql("SELECT vehicles.id, vehicles.customer_id, customers.name as customer_name, vehicles.make, vehicles.model, vehicles.engine_code, vehicles.ecu_id, vehicles.vin FROM vehicles LEFT JOIN customers ON vehicles.customer_id = customers.id ORDER BY vehicles.id DESC", conn), use_container_width=True)
        st.subheader("Diagnoses - Status + Evidence")
        st.dataframe(pd.read_sql("SELECT id, date, vin, vehicle, symptom, codes, status FROM diagnoses ORDER BY id DESC", conn), use_container_width=True)
    except Exception as e:
        st.error(str(e))
    st.divider()
    st.subheader("Backup - Safe")
    if st.button("CREATE SAFE BACKUP"):
        try:
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
            tmp.close()
            dest = sqlite3.connect(tmp.name)
            conn.backup(dest)
            dest.close()
            with open(tmp.name, "rb") as f:
                data = f.read()
            os.unlink(tmp.name)
            st.download_button("DOWNLOAD SAFE BACKUP (garam.db)", data, file_name="garam.db", mime="application/octet-stream")
            st.success("Safe backup created - download it now.")
        except Exception as e:
            st.error(f"Backup failed: {e}")
    st.caption("Restore: Close app, replace garam.db next to app.py with backup, restart. Never restore while running.")
    st.subheader("Clear All - Type DELETE to Confirm")
    confirm_text = st.text_input("Type DELETE to enable clear-all", placeholder="DELETE")
    if st.button("Clear All Database"):
        if confirm_text != "DELETE":
            st.error("Type DELETE exactly to confirm. Database NOT cleared.")
        else:
            conn.execute("DELETE FROM customers")
            conn.execute("DELETE FROM vehicles")
            conn.execute("DELETE FROM diagnoses")
            conn.execute("DELETE FROM tests")
            conn.execute("DELETE FROM jobs")
            conn.execute("DELETE FROM obd_logs")
            conn.execute("DELETE FROM evidence")
            conn.commit()
            st.success("Cleared - you typed DELETE.")
            st.rerun()

# ===== 10 REPORTS =====
if st.session_state.current_page == "10. Reports":
    st.header("Professional Reports - PDF with Evidence")
    if st.session_state.report:
        report = st.session_state.report
        st.write(f"**Status: {report.get('status','')}**")
        st.download_button("DOWNLOAD JSON REPORT", json.dumps(report, indent=4, ensure_ascii=False), file_name="garam_report.json", mime="application/json")
        if HAS_PDF:
            try:
                st.download_button("DOWNLOAD PDF REPORT WITH EVIDENCE", make_pdf(report), file_name="garam_report.pdf", mime="application/pdf")
            except Exception as e:
                st.warning(f"PDF failed ({e}) - Use TXT below.")
                st.download_button("DOWNLOAD TXT REPORT (Fallback)", f"GARAM V19.1\n{json.dumps(report, indent=2, ensure_ascii=False)}", file_name="garam_report.txt", mime="text/plain")
        else:
            st.download_button("DOWNLOAD TXT REPORT", f"GARAM V19.1\n{json.dumps(report, indent=2, ensure_ascii=False)}", file_name="garam_report.txt", mime="text/plain")
    else:
        st.info("Run Diagnosis Fault Tree + Generate Report to get PDF with evidence.")
    st.subheader("History")
    try:
        st.dataframe(pd.read_sql("SELECT date, vin, vehicle, symptom, codes, status FROM diagnoses ORDER BY id DESC LIMIT 100", conn), use_container_width=True)
    except Exception:
        pass

st.divider()
st.caption("GARAM V19.1 - WORKSHOP MANAGEMENT AND DIAGNOSTIC ASSISTANCE SOFTWARE (PROTOTYPE). Evidence-based. Not a substitute for manufacturer diagnostics. Landing Page Edition - For strangers + mechanics.")
