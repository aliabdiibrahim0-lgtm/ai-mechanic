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

st.set_page_config(page_title="GARAM AI MECHANIC PRO v12.1", page_icon="🔧", layout="wide")
VERSION = "12.1"
DB_FILE = "garam.db"

st.markdown("""
<style>
.stApp { background: #0b1017; color: #e8edf2; }
section[data-testid="stSidebar"] { background: #111a25; }
h1, h2, h3 { color: #f2b84b; }
div[data-testid="stMetric"] { background: #131e2b; padding: 12px; border-radius: 10px; }
.stButton>button { border: 1px solid #d59b32; border-radius: 8px; }
</style>
""", unsafe_allow_html=True)

def safe_pdf_text(s):
    if s is None:
        return ""
    s = str(s)
    for k, v in {"€": "EUR ", "🔴": "[RED]", "🟡": "[YELLOW]", "🟢": "[CHECK]", "🔧": "", "🔌": "", "👤": "", "🚗": "", "📜": "", "💾": "", "📄": "", "⬇️": "", "🗑️": "", "🧹": "", "🔄": "", "⚠️": "WARNING:", "✅": "OK", "❌": "X", "—": "-", "–": "-", "’": "'", "“": '"', "”": '"'}.items():
        s = s.replace(k, v)
    return s.encode("latin-1", errors="ignore").decode("latin-1")

def get_db():
    conn = sqlite3.connect(DB_FILE, check_same_thread=False)
    conn.execute("CREATE TABLE IF NOT EXISTS customers (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, phone TEXT, created TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS vehicles (id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER, make TEXT, model TEXT, year INTEGER, engine TEXT, fuel TEXT, mileage INTEGER, vin TEXT, created TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS diagnoses (id INTEGER PRIMARY KEY AUTOINCREMENT, vin TEXT, vehicle TEXT, symptom TEXT, codes TEXT, date TEXT, status TEXT, report_json TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS tests (id INTEGER PRIMARY KEY AUTOINCREMENT, component TEXT, circuit TEXT, instrument TEXT, expected TEXT, measured TEXT, result TEXT, notes TEXT, time TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, job_number TEXT, technician TEXT, concern TEXT, repairs TEXT, verification TEXT, date TEXT, cost REAL)")
    conn.execute("CREATE TABLE IF NOT EXISTS obd_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, vin TEXT, rpm TEXT, coolant TEXT, speed TEXT, fuel_trim TEXT, voltage TEXT, codes TEXT, date TEXT)")
    conn.commit()
    return conn
conn = get_db()

COSTS = {"P0100": (120, 250), "P0101": (80, 200), "P0110": (60, 150), "P0115": (70, 180), "P0128": (150, 350), "P0130": (120, 280), "P0171": (80, 300), "P0172": (100, 350), "P0201": (150, 400), "P0300": (100, 500), "P0301": (80, 300), "P0325": (120, 300), "P0335": (100, 280), "P0340": (120, 300), "P0401": (150, 500), "P0402": (150, 500), "P0420": (400, 1200), "P0442": (40, 150), "P0455": (40, 200), "P0500": (100, 250), "P0562": (80, 350), "P0700": (200, 800), "P0299": (250, 900), "P2002": (200, 900), "P0087": (200, 700), "P0606": (500, 1500), "P2459": (150, 600), "P0016": (300, 1000)}
def cost_for(code):
    if code in COSTS:
        lo, hi = COSTS[code]
        return f"EUR {lo} - EUR {hi} (parts + labour, estimate)"
    return "Cost: Ask garage - manufacturer specific"

# --- PROFESSIONAL DANGER + CONFIDENCE ---
def danger_level(codes, warnings, symptom=""):
    if "Oil pressure" in warnings:
        return "RED - STOP ENGINE IMMEDIATELY - Oil pressure warning. Do not drive."
    if "Coolant temperature" in warnings or symptom == "Overheating":
        return "RED - STOP - Overheating risk. Allow to cool. Do not open hot coolant cap."
    if "Brake warning" in warnings:
        return "RED - STOP - Brake warning. Do not drive if braking is impaired."
    if "P0335" in codes or "P0340" in codes:
        return "RED - Crank/Cam sensor fault - Engine may stall / not start."
    if "P0087" in codes:
        return "RED - Low fuel pressure - Engine may stall."
    if "P0606" in codes:
        return "RED - ECU processor fault - Specialist check with OEM data required."
    if codes or warnings:
        return "YELLOW - GO TO GARAGE SOON - Drive carefully, avoid high load. P0420 catalyst alone is NOT a stop-driving fault."
    return "NO URGENT FAULT FOUND IN ENTERED DATA - This does NOT mean vehicle is safe. No codes entered does not equal no fault."

def confidence_for(code, symptom, warnings, notes):
    # Professional confidence: code alone = Low, code + matching symptom = Medium, code + symptom + warning + notes = High, never Confirmed without test
    score = 1
    symptom_map = {"P0300": ["Rough idle", "Poor acceleration"], "P0301": ["Rough idle"], "P0171": ["Rough idle", "Poor acceleration"], "P0299": ["Turbo / no power", "Poor acceleration"], "P2002": ["DPF warning"], "P0420": ["Excessive fuel consumption"], "P0562": ["Battery / charging warning"], "P0401": ["Poor acceleration"]}
    if symptom in symptom_map.get(code, []):
        score += 1
    if "Check engine" in warnings:
        score += 1
    if notes and len(notes.strip()) > 10:
        score += 1
    if score <= 1:
        return "Low - Code only, no matching symptom. Needs verification."
    if score == 2:
        return "Medium - Code + matching symptom or warning. Still needs test."
    return "High - Code + symptom + warning/notes align. Still NEEDS VERIFICATION by test - not confirmed."

def make_pdf(report):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, safe_pdf_text("GARAM AI MECHANIC"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 8, safe_pdf_text(f"PROFESSIONAL WORKSHOP REPORT - v{VERSION}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, safe_pdf_text(f"Generated: {report['generated']}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, safe_pdf_text(f"Vehicle: {report['vehicle']}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, safe_pdf_text(f"Symptom: {report['symptom']} | Timing: {report['timing']}"), new_x="LMARGIN", new_y="NEXT")
    pdf.multi_cell(0, 8, safe_pdf_text(f"Diagnosis Status: {report.get('status','NEEDS VERIFICATION')}"))
    pdf.multi_cell(0, 8, safe_pdf_text(f"Danger: {report.get('danger','')}"))
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 10, safe_pdf_text("Fault Code Analysis - Possible Causes, Not Confirmed Faults"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    for item in report["fault_codes"]:
        pdf.multi_cell(0, 6, safe_pdf_text(f"{item['code']} - {item['description']}\nConfidence: {item.get('confidence','')}\nCost: {item.get('cost','')}\nPossible Causes: {', '.join(item['possible_causes'])}\nTests Still Required: {', '.join(item['tests'])}\n"))
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 10, safe_pdf_text("Tests Still Required"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    for c in report["recommended_checks"]:
        pdf.multi_cell(0, 6, safe_pdf_text(f"- {c}"))
    pdf.ln(4)
    pdf.multi_cell(0, 6, safe_pdf_text(f"Notes: {report['technician_notes']}\n\n{report['disclaimer']}"))
    return bytes(pdf.output())

OBD = {
    "P0100": {"name": "Mass Air Flow Circuit", "causes": ["MAF sensor fault", "Damaged wiring", "Poor connector"], "tests": ["Inspect MAF connector/wiring", "Check power/ground per OEM", "Compare airflow vs OEM spec"]},
    "P0101": {"name": "Mass Air Flow Range/Performance", "causes": ["Dirty MAF", "Air leak", "Blocked air filter"], "tests": ["Inspect air filter", "Inspect intake pipes", "Check for unmetered air"]},
    "P0110": {"name": "Intake Air Temperature Sensor", "causes": ["IAT sensor failure", "Open/short circuit"], "tests": ["Compare cold-soak vs ambient", "Inspect connector", "Check circuit per diagram"]},
    "P0115": {"name": "Coolant Temperature Sensor Circuit", "causes": ["ECT sensor fault", "Wiring damage"], "tests": ["Check coolant cold", "Compare cold-soak vs ambient", "Inspect wiring"]},
    "P0128": {"name": "Coolant Temp Below Thermostat Regulation", "causes": ["Thermostat stuck open", "ECT error", "Low coolant"], "tests": ["Check coolant cold", "Monitor warm-up", "Check thermostat per OEM"]},
    "P0130": {"name": "Oxygen Sensor Circuit Bank 1 Sensor 1", "causes": ["O2 sensor fault", "Wiring damage", "Exhaust leak"], "tests": ["Inspect wiring", "Check exhaust leaks", "Test heater circuit"]},
    "P0171": {"name": "System Too Lean Bank 1", "causes": ["Vacuum leak", "Low fuel pressure", "MAF error", "PCV leak"], "tests": ["Inspect vacuum/PCV hoses", "Check fuel trims", "Smoke-test intake", "Check fuel pressure per OEM"]},
    "P0172": {"name": "System Too Rich Bank 1", "causes": ["Leaking injector", "High fuel pressure", "MAF error"], "tests": ["Review fuel trims", "Check fuel pressure", "Inspect purge valve"]},
    "P0201": {"name": "Injector Circuit Cylinder 1", "causes": ["Injector fault", "Connector/wiring fault"], "tests": ["Inspect injector connector", "Check wiring per OEM", "Use approved test equipment"]},
    "P0300": {"name": "Random/Multiple Cylinder Misfire", "causes": ["Ignition problem", "Fuel delivery", "Vacuum leak", "Compression"], "tests": ["Check misfire counters", "Inspect plugs/coils", "Check fuel delivery", "Check compression"]},
    "P0301": {"name": "Cylinder 1 Misfire", "causes": ["Spark plug", "Coil", "Injector", "Compression"], "tests": ["Inspect cyl 1 plug", "Check coil/connector", "Check injector", "Compression test if needed"]},
    "P0325": {"name": "Knock Sensor Circuit", "causes": ["Knock sensor fault", "Wiring damage"], "tests": ["Inspect wiring", "Check mounting", "Follow OEM procedure"]},
    "P0335": {"name": "Crankshaft Position Sensor Circuit", "causes": ["Crank sensor fault", "Wiring damage"], "tests": ["Check RPM while cranking", "Inspect wiring", "Check signal"]},
    "P0340": {"name": "Camshaft Position Sensor Circuit", "causes": ["Cam sensor fault", "Wiring", "Timing"], "tests": ["Check connector", "Review cam/crank sync", "Inspect timing"]},
    "P0016": {"name": "Crank/Cam Correlation", "causes": ["Timing chain stretch", "VVT fault", "Sensor fault"], "tests": ["Check cam/crank sync", "Inspect timing per OEM", "Check VVT solenoid"]},
    "P0401": {"name": "EGR Flow Insufficient", "causes": ["Blocked EGR passages", "EGR valve fault"], "tests": ["Inspect passages", "Test valve", "Check feedback data"]},
    "P0402": {"name": "EGR Flow Excessive", "causes": ["EGR stuck open", "Control fault"], "tests": ["Test EGR valve", "Check control signal"]},
    "P0420": {"name": "Catalyst Efficiency Below Threshold", "causes": ["Catalyst deterioration - NOT confirmed", "Exhaust leak", "O2 sensor problem", "Misfire - fix misfire first"], "tests": ["Resolve misfires first - Do NOT replace catalyst for P0420 alone", "Check fuel mixture", "Inspect exhaust leaks", "Review O2 signals"]},
    "P0442": {"name": "EVAP Small Leak", "causes": ["Fuel cap seal", "EVAP hose leak", "Purge valve"], "tests": ["Inspect fuel cap", "Inspect hoses", "Approved smoke test"]},
    "P0455": {"name": "EVAP Large Leak", "causes": ["Disconnected hose", "Fuel cap", "Vent valve"], "tests": ["Inspect connections", "Inspect fuel cap", "Approved smoke test"]},
    "P0500": {"name": "Vehicle Speed Sensor", "causes": ["Speed sensor fault", "Wiring", "Tone ring"], "tests": ["Compare wheel speeds", "Inspect wiring", "Inspect tone ring"]},
    "P0562": {"name": "System Voltage Low", "causes": ["Weak battery", "Alternator fault", "Poor ground"], "tests": ["Test battery", "Test charging under load", "Inspect terminals/grounds"]},
    "P0700": {"name": "Transmission Control System Request", "causes": ["Transmission module fault stored"], "tests": ["Scan transmission module directly", "Retrieve manufacturer codes", "Review live data"]},
    "P0299": {"name": "Turbo Underboost", "causes": ["Boost leak", "Actuator fault", "Wastegate stuck"], "tests": ["Inspect boost pipes/intercooler", "Check actuator", "Check boost vs OEM spec"]},
    "P2002": {"name": "DPF Efficiency Below Threshold", "causes": ["DPF soot load - check Gate", "Sensor fault", "Short trips"], "tests": ["DO NOT force regen until DPF Gate passed", "Check soot, diff pressure, oil dilution, sensors", "Follow OEM only"]},
    "P0087": {"name": "Fuel Rail Pressure Too Low", "causes": ["Fuel pump fault", "Blocked filter", "Leaking injector"], "tests": ["Check fuel pressure live data", "Inspect filter/pump", "Check for leaks"]},
    "P0606": {"name": "ECU Processor Fault", "causes": ["ECU internal fault", "Voltage spike"], "tests": ["Check voltage/grounds", "Clear and re-scan", "Refer to OEM - no DIY flash"]},
    "P2459": {"name": "DPF Regeneration Frequency", "causes": ["Short trips", "DPF loading", "Sensor fault"], "tests": ["Review driving pattern", "Check DPF data", "Use DPF Gate before any regen"]},
}
SYMPTOMS = {
    "Engine will not start": ["Check battery/cranking", "Check fuel supply/pressure", "Check crank RPM signal", "Check ignition/injection commands", "Check compression/timing"],
    "Rough idle": ["Scan all modules", "Review fuel trims", "Inspect vacuum/PCV", "Check misfire counters", "Check ignition/compression"],
    "Overheating": ["Stop if unsafe", "Cool completely before checking coolant", "Inspect leaks", "Check fan", "Check thermostat/water pump per OEM"],
    "Poor acceleration": ["Scan codes", "Review throttle/airflow", "Check fuel delivery", "Inspect boost/intake leaks", "Check transmission"],
    "Excessive fuel consumption": ["Review fuel trims", "Check coolant temp", "Inspect MAF/MAP", "Check O2 sensor", "Inspect injectors/purge"],
    "Battery / charging warning": ["Test battery", "Measure charging under load", "Check voltage drop", "Inspect alternator", "Scan charging modules"],
    "Brake warning": ["Do not drive if braking impaired", "Check fluid safely", "Inspect leaks", "Scan ABS", "Inspect brakes"],
    "Transmission slipping": ["Scan transmission module", "Review temp/speed", "Inspect leaks", "Check fluid per OEM", "Investigate wiring/sensors"],
    "Turbo / no power": ["Inspect boost pipes", "Check actuator", "Scan P0299", "Check DPF - use Gate", "Check air filter"],
    "DPF warning": ["DO NOT force regen/highway drive until Gate passed", "Check soot, diff pressure, oil dilution, sensors", "Follow OEM only"],
}
PID_GUIDE = {"Engine RPM": "Warm idle often 600-1000 RPM, specs vary.", "Coolant Temperature": "Many engines 80-105C warm. Verify OEM.", "Intake Air Temperature": "Cold soak vs ambient.", "Short Term Fuel Trim": "Large persistent corrections need investigation.", "Long Term Fuel Trim": "Persistent +-10% justifies checks.", "MAF": "Per engine size/load/OEM.", "MAP": "Key-on engine-off vs barometric.", "Control Module Voltage": "Low voltage causes misleading faults.", "Throttle Position": "Commanded vs actual.", "Vehicle Speed": "Compare wheel speeds.", "DPF Soot Load": "High soot alone is NOT permission to regen - check Gate.", "Boost Pressure": "Actual vs requested boost."}
if "report" not in st.session_state:
    st.session_state.report = None
if "obd_data" not in st.session_state:
    st.session_state.obd_data = None
if "obd_connected" not in st.session_state:
    st.session_state.obd_connected = False
if "clear_confirm" not in st.session_state:
    st.session_state.clear_confirm = False

def validate_vin(vin):
    vin = vin.strip().upper()
    if not vin:
        return None, "No VIN supplied."
    if not re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", vin):
        return False, "VIN invalid. 17 chars, excludes I, O, Q."
    return True, "VIN format accepted."
def create_report(vehicle, symptom, timing, warnings, codes, notes, checks, danger, status):
    return {"application": "GARAM AI MECHANIC", "version": VERSION, "generated": datetime.now().isoformat(timespec="seconds"), "vehicle": vehicle, "symptom": symptom, "timing": timing, "warning_lights": warnings, "fault_codes": codes, "technician_notes": notes, "recommended_checks": checks, "danger": danger, "status": status, "disclaimer": "Advanced diagnostic and workshop-support only. Not a substitute for manufacturer-specific diagnostics. Possible causes are not confirmed faults. Verify procedures, specs, wiring and repairs using manufacturer service information."}

st.sidebar.title("GARAM AI")
st.sidebar.caption(f"PRO WORKSHOP - v{VERSION}")
st.sidebar.subheader("Customer")
new_cust_name = st.sidebar.text_input("New customer name")
new_cust_phone = st.sidebar.text_input("New customer phone")
if st.sidebar.button("Save New Customer"):
    if new_cust_name:
        conn.execute("INSERT INTO customers (name, phone, created) VALUES (?,?,?)", (new_cust_name, new_cust_phone, datetime.now().isoformat(timespec="minutes")))
        conn.commit(); st.sidebar.success(f"Saved {new_cust_name}"); st.rerun()
    else:
        st.sidebar.warning("Enter name first")
cust_rows = conn.execute("SELECT id, name, phone FROM customers ORDER BY id DESC").fetchall()
cust_options = ["Walk-in (no customer)"] + [f"{r[0]} - {r[1]} ({r[2]})" for r in cust_rows]
selected_cust = st.sidebar.selectbox("Select Customer for this vehicle", cust_options)
selected_cust_id = None
selected_cust_name = "Walk-in"
if selected_cust != "Walk-in (no customer)":
    try:
        selected_cust_id = int(selected_cust.split(" - ")[0])
        selected_cust_name = selected_cust
    except Exception:
        pass
st.sidebar.divider()
st.sidebar.subheader("Vehicle")
make = st.sidebar.selectbox("Vehicle manufacturer", ["Unknown", "Toyota", "Ford", "Volkswagen", "BMW", "Mercedes-Benz", "Honda", "Hyundai", "Kia", "Nissan", "Renault", "Peugeot", "Fiat", "Opel", "Audi", "Volvo", "Other"])
model = st.sidebar.text_input("Vehicle model")
year = st.sidebar.number_input("Model year", min_value=1950, max_value=date.today().year + 1, value=2018)
engine = st.sidebar.text_input("Engine / displacement")
fuel = st.sidebar.selectbox("Fuel type", ["Unknown", "Petrol", "Diesel", "Hybrid", "Electric", "LPG/CNG"])
mileage = st.sidebar.number_input("Mileage (km)", min_value=0, max_value=2000000, value=120000, step=1000)
vin = st.sidebar.text_input("VIN (optional)", max_chars=17)
if vin:
    valid, message = validate_vin(vin)
    st.sidebar.success(message) if valid else st.sidebar.warning(message)
if st.sidebar.button("Save Vehicle to Database"):
    conn.execute("INSERT INTO vehicles (customer_id, make, model, year, engine, fuel, mileage, vin, created) VALUES (?,?,?,?,?,?,?,?,?)", (selected_cust_id, make, model, int(year), engine, fuel, int(mileage), vin.upper() if vin else "", datetime.now().isoformat(timespec="minutes")))
    conn.commit(); st.sidebar.success(f"Vehicle saved - linked to customer ID: {selected_cust_id}")
if vin:
    hist = conn.execute("SELECT date, symptom, codes FROM diagnoses WHERE vin=? ORDER BY id DESC LIMIT 5", (vin.upper(),)).fetchall()
    if hist:
        st.sidebar.subheader("History for this VIN")
        for h in hist:
            st.sidebar.caption(f"{h[0]} - {h[1]} - {h[2]}")

st.title("GARAM AI MECHANIC")
st.subheader("PROFESSIONAL WORKSHOP EDITION - v12.1")
st.caption("WORKSHOP DIAGNOSTIC MANAGEMENT SYSTEM | AI Diagnosis + Live OBD-II + Customers & Vehicles + Professional Reports | Advanced support, not a substitute for manufacturer diagnostics.")
# Professional concept bar
c1, c2, c3, c4 = st.columns(4)
c1.metric("AI Diagnosis", "Faults + Symptoms + Guided Tests")
c2.metric("Live OBD-II", "Codes + Sensors + Live Readings")
c3.metric("Customers & Vehicles", "History + Service Records")
c4.metric("Professional Reports", "PDF Diagnosis + Repair Reports")
tabs = st.tabs(["Diagnosis", "OBD-II Library", "Live OBD Connection", "Live Data CSV", "Guided Tests", "Wiring Tests", "Service Planner", "ECU Support", "Customers & DB", "Reports"])

with tabs[0]:
    st.header("Advanced vehicle diagnosis")
    st.info("Diagnosis Status: NEEDS VERIFICATION - This system lists possible causes and tests still required. It never confirms a fault from a code alone.")
    col1, col2 = st.columns(2)
    with col1:
        symptom = st.selectbox("Main vehicle problem", list(SYMPTOMS.keys()) + ["Other"])
        timing = st.selectbox("When does the problem happen?", ["All the time", "Cold start", "When warm", "At idle", "Under acceleration", "At cruising speed", "Intermittently"])
    with col2:
        warnings = st.multiselect("Warning lights", ["Check engine", "Oil pressure", "Coolant temperature", "Battery", "ABS", "Airbag", "Transmission", "DPF", "Glow plug", "Other"])
        codes_input = st.text_area("OBD-II fault codes", placeholder="Example: P0301, P0171, P0299")
    notes = st.text_area("Technician observations", placeholder="Noise, smell, recent repairs, driving conditions...")
    # Verification checklist - only way to move from NEEDS VERIFICATION to CONFIRMED
    st.subheader("Verification - Tick ONLY what you actually tested")
    v1 = st.checkbox("I checked live data / freeze frame for this fault")
    v2 = st.checkbox("I performed the recommended electrical / mechanical test")
    v3 = st.checkbox("I compared measurement to OEM specification")
    verified = v1 and v2 and v3
    status = "CONFIRMED BY TEST - Technician verified with OEM spec" if verified else "NEEDS VERIFICATION - Possible causes only, tests still required"
    st.write(f"**Current Diagnosis Status: {status}**")
    if st.button("RUN PRO DIAGNOSIS", type="primary", use_container_width=True):
        codes = sorted(set(re.findall(r"[PBCU][0-9A-F]{4}", codes_input.upper())))
        code_results = []
        for code in codes:
            if code in OBD:
                d = OBD[code]
                code_results.append({"code": code, "description": d["name"], "possible_causes": d["causes"], "tests": d["tests"], "cost": cost_for(code), "confidence": confidence_for(code, symptom, warnings, notes), "status": status})
            else:
                code_results.append({"code": code, "description": "Not found in library", "possible_causes": ["Manufacturer-specific or unsupported code"], "tests": ["Read exact definition per OEM", "Check freeze-frame", "Scan relevant module"], "cost": cost_for(code), "confidence": "Low - Unknown code, needs OEM data", "status": status})
        checks = SYMPTOMS.get(symptom, ["Record exact conditions", "Scan all modules", "Inspect power/grounds/connectors", "Review live data", "Compare with OEM specs"])
        vehicle = {"make": make, "model": model, "year": int(year), "engine": engine, "fuel": fuel, "mileage_km": int(mileage), "VIN": vin or "Not supplied", "customer": selected_cust_name, "customer_id": selected_cust_id}
        danger = danger_level(codes, warnings, symptom)
        st.session_state.report = create_report(vehicle, symptom, timing, warnings, code_results, notes, checks, danger, status)
        conn.execute("INSERT INTO diagnoses (vin, vehicle, symptom, codes, date, status, report_json) VALUES (?,?,?,?,?,?,?)", (vin.upper() if vin else "", f"{make} {model}", symptom, ", ".join(codes) or "None", datetime.now().strftime("%Y-%m-%d %H:%M"), status, json.dumps(st.session_state.report, ensure_ascii=False)))
        conn.commit()
    if st.session_state.report:
        report = st.session_state.report
        st.success("Report generated + saved.")
        st.write(f"**Diagnosis Status: {report.get('status','NEEDS VERIFICATION')}**")
        if report.get("danger","").startswith("RED"):
            st.error(report["danger"])
        elif report.get("danger","").startswith("YELLOW"):
            st.warning(report["danger"])
        else:
            st.info(report["danger"])
        st.write("### Vehicle"); st.json(report["vehicle"])
        st.write("### Symptom"); st.write(report["symptom"]); st.write("Occurrence:", report["timing"])
        st.write("### Fault Code Analysis - Possible Causes, Tests Still Required")
        total_lo = 0; total_hi = 0
        if report["fault_codes"]:
            for item in report["fault_codes"]:
                with st.expander(f"{item['code']} - {item['description']}", expanded=True):
                    st.write(f"**Status: {item.get('status','NEEDS VERIFICATION')}**")
                    st.write(f"**Confidence: {item.get('confidence','')}**")
                    st.write(f"**Estimated Cost: {item.get('cost','')}**")
                    st.write("**Possible causes - NOT confirmed**")
                    for c in item["possible_causes"]:
                        st.write("- " + c)
                    st.write("**Tests still required**")
                    for t in item["tests"]:
                        st.write("- " + t)
                    m = re.findall(r"EUR (\d+)", item.get("cost",""))
                    if len(m) >= 2:
                        total_lo += int(m[0]); total_hi += int(m[1])
            if total_lo > 0:
                st.metric("Total Estimated Repair Cost", f"EUR {total_lo} - EUR {total_hi}")
        else:
            st.info("No fault codes entered. This does NOT mean no fault exists.")
        st.write("### Guided diagnostic sequence")
        for n, chk in enumerate(report["recommended_checks"], 1):
            st.write(f"{n}. {chk}")
        st.warning("Do not replace a component based only on a fault code. Confirm through testing.")

with tabs[1]:
    st.header("OBD-II offline fault-code library")
    search = st.text_input("Search code or description", placeholder="P0301, misfire, airflow, turbo, DPF...")
    results = []
    for code, data in OBD.items():
        searchable = (code + " " + data["name"] + " " + " ".join(data["causes"])).lower()
        if search.lower() in searchable:
            results.append((code, data))
    for code, data in results:
        with st.expander(f"{code} - {data['name']}"):
            st.write(f"**Cost: {cost_for(code)}**")
            st.write("**Possible causes - not confirmed**")
            for c in data["causes"]:
                st.write("- " + c)
            st.write("**Tests still required**")
            for t in data["tests"]:
                st.write("- " + t)
    st.caption(f"{len(results)} matching codes from {len(OBD)}-code base. Expandable base, not full OEM database.")

with tabs[2]:
    st.header("Live OBD Connection - Real Car")
    st.info("On Render this tab cannot connect - Render has no car. Use Windows + ELM327. Connection closes safely on Disconnect.")
    if not HAS_OBD:
        st.error("OBD library not installed. On Windows: pip install obd pyserial")
    else:
        st.success("OBD library ready.")
    port_input = st.text_input("COM Port (Windows) - Example COM5, COM7", placeholder="COM5")
    baud = st.selectbox("Baudrate - try 38400 first, then 9600 for older adapters", [38400, 9600, 115200])
    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button("CONNECT TO CAR", type="primary"):
            if not HAS_OBD:
                st.error("Install obd library on Windows first")
            elif not port_input:
                st.error("Enter COM port")
            else:
                try:
                    old = st.session_state.get("_obd_obj")
                    if old:
                        try:
                            old.close()
                        except Exception:
                            pass
                    with st.spinner(f"Connecting to {port_input} at {baud}... Ignition must be ON"):
                        connection = obd.OBD(port_input, baudrate=int(baud), fast=False, timeout=10)
                        if connection.is_connected():
                            st.session_state._obd_obj = connection
                            st.session_state.obd_connected = True
                            st.success(f"CONNECTED! Protocol: {connection.protocol_name()}")
                        else:
                            st.session_state.obd_connected = False
                            st.error("Not connected - Check adapter, ignition ON, Bluetooth paired, COM port, try other baudrate.")
                except Exception as e:
                    st.session_state.obd_connected = False
                    st.error(f"Connection failed: {e}")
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
    with c3:
        st.write(f"Status: {'CONNECTED' if st.session_state.obd_connected else 'NOT CONNECTED'}")
    if st.button("READ CODES + LIVE DATA FROM CAR"):
        if not HAS_OBD or not st.session_state.get("_obd_obj") or not st.session_state.obd_connected:
            st.warning("Connect first")
        else:
            try:
                connection = st.session_state._obd_obj
                dtc = connection.query(obd.commands.GET_DTC)
                codes_list = []
                if dtc and dtc.value:
                    codes_list = [str(c[0]) if isinstance(c, tuple) else str(c) for c in dtc.value]
                    st.warning(f"Fault codes from car: {', '.join(codes_list)} - Stored codes, not confirmed faults.")
                else:
                    st.success("No fault codes stored. Does NOT prove fault-free - check pending codes and other modules.")
                data = {}
                for label, cmd in [("RPM", obd.commands.RPM), ("Coolant", obd.commands.COOLANT_TEMP), ("Speed", obd.commands.SPEED), ("Short Fuel Trim", obd.commands.SHORT_FUEL_TRIM_1), ("Long Fuel Trim", obd.commands.LONG_FUEL_TRIM_1), ("MAF", obd.commands.MAF), ("Throttle", obd.commands.THROTTLE_POS), ("Voltage", obd.commands.ELM_VOLTAGE)]:
                    try:
                        r = connection.query(cmd)
                        data[label] = str(r.value) if r and r.value is not None else "No data"
                    except Exception:
                        data[label] = "No data"
                st.session_state.obd_data = data
                st.write("### Live Data From Your Car"); st.json(data)
                conn.execute("INSERT INTO obd_logs (vin, rpm, coolant, speed, fuel_trim, voltage, codes, date) VALUES (?,?,?,?,?,?,?,?)", (vin.upper() if vin else "", data.get("RPM",""), data.get("Coolant",""), data.get("Speed",""), data.get("Short Fuel Trim",""), data.get("Voltage",""), ", ".join(codes_list), datetime.now().isoformat(timespec="minutes")))
                conn.commit(); st.success("Live OBD log saved")
                if codes_list:
                    st.info(f"Copy to Diagnosis tab: {', '.join(codes_list)}")
            except Exception as e:
                st.error(f"Read failed: {e} - Try Disconnect then Connect again")
    st.divider()
    st.subheader("Clear Fault Codes - Confirmation Required")
    st.warning("Only clear AFTER repair. Clearing does not fix fault - it will return if fault remains.")
    st.session_state.clear_confirm = st.checkbox("I confirm: Repair is done, I understand clearing does not fix fault, and I have authorization for this vehicle.", value=st.session_state.clear_confirm)
    if st.button("CLEAR CODES FROM CAR"):
        if not st.session_state.clear_confirm:
            st.error("Tick confirmation checkbox first.")
        elif not st.session_state.get("_obd_obj") or not st.session_state.obd_connected:
            st.warning("Connect first")
        else:
            try:
                result = st.session_state._obd_obj.query(obd.commands.CLEAR_DTC)
                # Report whether clearing succeeded - check rescan
                st.success(f"Clear command sent. Result: {result.value if result else 'No response'} - Rescan to confirm codes are gone. If they return, fault remains.")
                st.session_state.clear_confirm = False
            except Exception as e:
                st.error(f"Clear FAILED: {e} - Codes NOT cleared. Check connection and try again.")
    st.subheader("OBD Logs History")
    try:
        st.dataframe(pd.read_sql("SELECT * FROM obd_logs ORDER BY id DESC LIMIT 20", conn), use_container_width=True)
    except Exception:
        pass

with tabs[3]:
    st.header("Live OBD data analysis - CSV + Graphs")
    st.write("Upload CSV from scanner for graphs and sensor comparison.")
    uploaded = st.file_uploader("Upload live-data CSV", type=["csv"])
    if uploaded:
        try:
            df = pd.read_csv(uploaded)
            st.dataframe(df.head(300), use_container_width=True)
            numeric_columns = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
            if numeric_columns:
                selected = st.multiselect("Select sensor readings", numeric_columns, default=numeric_columns[:5])
                for column in selected:
                    values = pd.to_numeric(df[column], errors="coerce").dropna()
                    if len(values):
                        st.write(f"**{column}** - Min: {values.min():.2f}, Max: {values.max():.2f}, Avg: {values.mean():.2f}, Latest: {values.iloc[-1]:.2f}")
                if selected:
                    chart_column = st.selectbox("Choose sensor to plot", selected)
                    st.line_chart(pd.to_numeric(df[chart_column], errors="coerce").dropna())
                    if len(selected) >= 2:
                        st.write("Sensor comparison - select 2 sensors to compare")
                        comp = st.multiselect("Compare sensors", selected, default=selected[:2])
                        if len(comp) >= 2:
                            st.line_chart(df[comp])
        except Exception as e:
            st.error(f"Could not read CSV: {e}")
    st.subheader("PID interpretation reference")
    for pid, meaning in PID_GUIDE.items():
        st.write(f"**{pid}:** {meaning}")

with tabs[4]:
    st.header("Guided fault-isolation procedures")
    st.error("DPF SAFETY GATE - A regeneration must ONLY be considered after ALL boxes are checked AND OEM procedure followed. Never recommend highway drive or forced regen on symptoms alone.")
    dpf_gate = {}
    for item in ["Soot load checked from live data / scan tool", "Differential pressure sensor checked - no sensor fault", "Oil dilution / oil level checked - not overfilled/diluted", "No other relevant faults present (EGR, injector, turbo, sensor faults fixed first)", "Coolant temp and engine conditions meet OEM requirements", "Manufacturer procedure for THIS exact engine read and understood", "Safe location, parking brake on, no flammables nearby, technician present"]:
        dpf_gate[item] = st.checkbox(item, key="dpf_gate_" + item)
    gate_passed = all(dpf_gate.values())
    if gate_passed:
        st.success("DPF Gate PASSED - Follow ONLY OEM procedure for this engine. If OEM says do not regen, do not regen.")
    else:
        st.warning(f"DPF Gate NOT passed ({sum(dpf_gate.values())}/{len(dpf_gate)}). Do NOT force regen or advise highway drive.")
    test_type = st.selectbox("Choose procedure", ["No-start diagnosis", "Lean mixture diagnosis", "Misfire diagnosis", "Overheating diagnosis", "Charging system diagnosis", "Parasitic battery drain", "Turbo / Boost diagnosis", "DPF diagnosis - Gate Required"])
    test_plans = {
        "No-start diagnosis": ["Test battery/cranking voltage.", "Confirm cranking speed.", "Check if scan tool sees RPM.", "Check fuel delivery.", "Check ignition/injection safely.", "Check compression/timing if required."],
        "Lean mixture diagnosis": ["Record fuel trims warm idle.", "Compare at raised RPM.", "Inspect vacuum/PCV.", "Approved smoke test.", "Review MAF/MAP.", "Check fuel pressure vs OEM."],
        "Misfire diagnosis": ["Identify cylinder via counters.", "Inspect plug/coil.", "Check injector.", "Inspect intake leaks.", "Compression/leak-down if required.", "Fix root cause before condemning catalyst."],
        "Overheating diagnosis": ["Stop if overheating.", "Never remove hot cap.", "Check coolant cold.", "Inspect leaks.", "Check fan.", "Test thermostat/pump per OEM."],
        "Charging system diagnosis": ["Test battery health.", "Measure charging under load.", "Inspect alternator connections.", "Voltage-drop tests.", "Inspect belt/tensioner.", "Scan charging modules."],
        "Parasitic battery drain": ["Charge/test battery.", "Allow modules to sleep.", "Measure current.", "Never crank with meter in series.", "Isolate circuits approved method.", "Repeat after repair."],
        "Turbo / Boost diagnosis": ["Inspect boost pipes/intercooler.", "Check actuator.", "Compare actual vs requested boost.", "Check air filter/intake.", "Scan P0299.", "Check DPF back-pressure - use Gate."],
        "DPF diagnosis - Gate Required": ["Pass DPF Gate FIRST.", "Check soot and diff pressure.", "Check temp sensors.", "Fix other faults first.", "Follow OEM regen ONLY if Gate passed.", "Recheck and record."],
    }
    st.write("### Diagnostic sequence")
    for i, step in enumerate(test_plans[test_type], 1):
        st.checkbox(f"{i}. {step}", key=f"test_{test_type}_{i}")

with tabs[5]:
    st.header("Electrical and sensor testing worksheet")
    st.warning("No vehicle-specific wiring diagrams or ECU pinouts embedded. Never guess pin numbers.")
    component = st.selectbox("Component", ["MAF sensor", "MAP sensor", "Coolant temperature sensor", "Crankshaft position sensor", "Camshaft position sensor", "Oxygen sensor", "Fuel injector", "Ignition coil", "Wheel speed sensor", "Alternator", "Turbo actuator", "DPF pressure sensor", "Other"])
    circuit = st.selectbox("Circuit", ["Power / reference", "Ground", "Signal", "Heater", "CAN communication", "Continuity"])
    instrument = st.selectbox("Instrument", ["Digital multimeter", "Oscilloscope", "Current clamp", "Scan tool", "Other"])
    expected = st.text_input("Expected value from service manual")
    measured = st.text_input("Measured value")
    result = st.selectbox("Test result", ["Not tested", "Pass", "Fail", "Inconclusive"])
    test_notes = st.text_area("Technician test notes")
    if st.button("SAVE TEST RESULT"):
        conn.execute("INSERT INTO tests (component, circuit, instrument, expected, measured, result, notes, time) VALUES (?,?,?,?,?,?,?,?)", (component, circuit, instrument, expected, measured, result, test_notes, datetime.now().isoformat(timespec="minutes")))
        conn.commit(); st.success("Test saved - permanent.")
    try:
        st.dataframe(pd.read_sql("SELECT * FROM tests ORDER BY id DESC LIMIT 50", conn), use_container_width=True)
    except Exception:
        pass

with tabs[6]:
    st.header("Preventive maintenance planner + Workshop Management")
    interval = st.number_input("Service interval (km)", min_value=1000, max_value=50000, value=10000, step=1000)
    last_service = st.number_input("Mileage at last service", min_value=0, max_value=2000000, value=max(0, int(mileage) - int(interval)), step=500)
    next_service = last_service + interval
    remaining = next_service - int(mileage)
    c1, c2, c3 = st.columns(3)
    c1.metric("Next service", f"{next_service:,} km"); c2.metric("Distance remaining", f"{remaining:,} km"); c3.metric("Status", "DUE / OVERDUE" if remaining <= 0 else "UPCOMING")
    for item in ["Engine oil and filter", "Air filter", "Cabin filter", "Brake fluid", "Coolant", "Brake pads and discs", "Tyres and pressure", "Drive belts", "Battery and charging", "Transmission service", "Timing belt/chain schedule", "DPF / AdBlue - check Gate before regen"]:
        st.checkbox(item, key="maintenance_" + item)

with tabs[7]:
    st.header("ECU diagnostic and workshop support")
    st.info("Supports planning and documentation. Does NOT flash, unlock, clone or program ECUs. Flashing requires OEM software + hardware + license.")
    for item in ["Identify ECU part number", "Record ECU software ID", "Save pre-repair scan", "Test battery/charging", "Obtain OEM programming procedure", "Use authorized files/equipment", "Confirm authorization/ownership", "Back up config where supported", "Follow recovery instructions", "Post-programming scan"]:
        st.checkbox(item, key="ecu_" + item)
    st.subheader("Workshop job record + Cost")
    job_number = st.text_input("Job / work order number")
    technician = st.text_input("Technician name")
    job_cost = st.number_input("Job cost (EUR)", min_value=0, value=0)
    customer_concern = st.text_area("Customer complaint")
    repairs = st.text_area("Repair work performed")
    verification = st.text_area("Post-repair verification")
    if st.button("SAVE WORKSHOP RECORD"):
        conn.execute("INSERT INTO jobs (job_number, technician, concern, repairs, verification, date, cost) VALUES (?,?,?,?,?,?,?)", (job_number, technician, customer_concern, repairs, verification, datetime.now().isoformat(timespec="minutes"), float(job_cost)))
        conn.commit(); st.success("Workshop record saved.")
    try:
        db_jobs = pd.read_sql("SELECT * FROM jobs ORDER BY id DESC LIMIT 50", conn)
        if not db_jobs.empty:
            st.dataframe(db_jobs, use_container_width=True)
            st.metric("Total Jobs Revenue", f"EUR {db_jobs['cost'].sum():.2f}")
    except Exception:
        pass

with tabs[8]:
    st.header("Customers & Vehicles - History and Service Records")
    try:
        st.subheader("Customers"); st.dataframe(pd.read_sql("SELECT * FROM customers ORDER BY id DESC", conn), use_container_width=True)
        st.subheader("Vehicles - with Customer Link"); st.dataframe(pd.read_sql("SELECT vehicles.id, vehicles.customer_id, customers.name as customer_name, vehicles.make, vehicles.model, vehicles.vin, vehicles.mileage FROM vehicles LEFT JOIN customers ON vehicles.customer_id = customers.id ORDER BY vehicles.id DESC", conn), use_container_width=True)
        st.subheader("All Diagnoses - with Status"); st.dataframe(pd.read_sql("SELECT id, date, vin, vehicle, symptom, codes, status FROM diagnoses ORDER BY id DESC", conn), use_container_width=True)
    except Exception as e:
        st.error(str(e))
    st.divider(); st.subheader("Backup - Safe SQLite Backup")
    st.caption("Uses SQLite backup API to temp file - safe even while in use.")
    if st.button("CREATE SAFE BACKUP"):
        try:
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db"); tmp.close()
            dest = sqlite3.connect(tmp.name); conn.backup(dest); dest.close()
            with open(tmp.name, "rb") as f:
                data = f.read()
            os.unlink(tmp.name)
            st.download_button("DOWNLOAD SAFE BACKUP (garam.db)", data, file_name="garam.db", mime="application/octet-stream")
            st.success("Safe backup created - download it now.")
        except Exception as e:
            st.error(f"Backup failed: {e}")
    st.caption("Restore on Windows: Close app, replace garam.db next to app.py with backup file, restart app. Never restore while app is running.")
    if st.button("Clear All Database (Danger)"):
        conn.execute("DELETE FROM customers"); conn.execute("DELETE FROM vehicles"); conn.execute("DELETE FROM diagnoses"); conn.execute("DELETE FROM tests"); conn.execute("DELETE FROM jobs"); conn.execute("DELETE FROM obd_logs"); conn.commit(); st.success("Cleared"); st.rerun()

with tabs[9]:
    st.header("Professional Reports - PDF Diagnosis and Repair Reports")
    if st.session_state.report:
        report = st.session_state.report
        st.write(f"**Diagnosis Status: {report.get('status','NEEDS VERIFICATION')}**")
        st.download_button("DOWNLOAD JSON REPORT", json.dumps(report, indent=4, ensure_ascii=False), file_name="garam_diagnostic_report.json", mime="application/json")
        if HAS_PDF:
            try:
                st.download_button("DOWNLOAD PROFESSIONAL PDF REPORT", make_pdf(report), file_name="garam_diagnostic_report.pdf", mime="application/pdf")
            except Exception as e:
                st.warning(f"PDF error: {e} - Use TXT instead")
        text_report = []
        text_report.append("GARAM AI MECHANIC"); text_report.append("PROFESSIONAL WORKSHOP REPORT v12.1"); text_report.append("=" * 45)
        text_report.append(f"Generated: {report['generated']}"); text_report.append(f"Vehicle: {report['vehicle']}"); text_report.append(f"Symptom: {report['symptom']}"); text_report.append(f"Status: {report.get('status','')}"); text_report.append(f"Danger: {report.get('danger','')}")
        for item in report["fault_codes"]:
            text_report.append(f"{item['code']} - {item['description']} - Confidence: {item.get('confidence','')} - Cost: {item.get('cost','')}")
        text_report.append(""); text_report.append(report["disclaimer"])
        st.download_button("DOWNLOAD TXT REPORT", "\n".join(text_report), file_name="garam_diagnostic_report.txt", mime="text/plain")
    else:
        st.info("Run a diagnosis to generate a report.")
    st.subheader("Diagnosis history")
    try:
        st.dataframe(pd.read_sql("SELECT date, vin, vehicle, symptom, codes, status FROM diagnoses ORDER BY id DESC LIMIT 100", conn), use_container_width=True)
    except Exception:
        pass

st.divider()
st.caption("GARAM AI MECHANIC PRO v12.1 - WORKSHOP DIAGNOSTIC MANAGEMENT SYSTEM. Advanced diagnostic and workshop-support. Not a substitute for manufacturer-specific diagnostics or a validated AI mechanic. ECU flashing requires OEM hardware + software + license - this app prepares, it does not flash.")
