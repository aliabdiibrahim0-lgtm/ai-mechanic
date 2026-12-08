import streamlit as st
import pandas as pd
import json
import re
import sqlite3
import os
import time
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

# ==========================================================
# GARAM AI MECHANIC - PROFESSIONAL WORKSHOP EDITION v12.0
# Full Software - Customers + Vehicles + Diagnosis + Real OBD
# + Live Data + Costs + Tests + Jobs + Reports + Database
# ==========================================================
st.set_page_config(page_title="GARAM AI MECHANIC PRO v12", page_icon="🔧", layout="wide")
VERSION = "12.0"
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

# ---------------- DATABASE ----------------
def get_db():
    conn = sqlite3.connect(DB_FILE, check_same_thread=False)
    conn.execute("CREATE TABLE IF NOT EXISTS customers (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, phone TEXT, created TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS vehicles (id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER, make TEXT, model TEXT, year INTEGER, engine TEXT, fuel TEXT, mileage INTEGER, vin TEXT, created TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS diagnoses (id INTEGER PRIMARY KEY AUTOINCREMENT, vin TEXT, vehicle TEXT, symptom TEXT, codes TEXT, date TEXT, report_json TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS tests (id INTEGER PRIMARY KEY AUTOINCREMENT, component TEXT, circuit TEXT, instrument TEXT, expected TEXT, measured TEXT, result TEXT, notes TEXT, time TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, job_number TEXT, technician TEXT, concern TEXT, repairs TEXT, verification TEXT, date TEXT, cost REAL)")
    conn.execute("CREATE TABLE IF NOT EXISTS obd_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, vin TEXT, rpm TEXT, coolant TEXT, speed TEXT, fuel_trim TEXT, voltage TEXT, codes TEXT, date TEXT)")
    conn.commit()
    return conn
conn = get_db()

# ---------------- COST ESTIMATES EUR ----------------
COSTS = {
    "P0100": (120, 250), "P0101": (80, 200), "P0110": (60, 150), "P0115": (70, 180),
    "P0128": (150, 350), "P0130": (120, 280), "P0171": (80, 300), "P0172": (100, 350),
    "P0201": (150, 400), "P0300": (100, 500), "P0301": (80, 300), "P0325": (120, 300),
    "P0335": (100, 280), "P0340": (120, 300), "P0401": (150, 500), "P0402": (150, 500),
    "P0420": (400, 1200), "P0442": (40, 150), "P0455": (40, 200), "P0500": (100, 250),
    "P0562": (80, 350), "P0700": (200, 800), "P0299": (250, 900), "P2002": (200, 900),
    "P0087": (200, 700), "P0606": (500, 1500), "P2459": (150, 600), "P0016": (300, 1000),
    "P0302": (80, 300), "P0303": (80, 300), "P0304": (80, 300), "P0400": (150, 500),
    "P0440": (40, 200), "P0505": (100, 300), "P0507": (80, 250), "P0170": (80, 300),
    "P0174": (80, 300), "P0175": (100, 350), "P0202": (150, 400), "P0203": (150, 400),
    "P0204": (150, 400), "P0422": (400, 1200), "P0430": (400, 1200), "P0446": (80, 250),
    "P0456": (40, 150), "P0463": (100, 300), "P0501": (100, 250), "P0560": (80, 350),
    "P0601": (500, 1500), "P0602": (300, 900), "P0603": (200, 800), "P0604": (300, 900),
    "P0605": (400, 1200), "P0610": (300, 900), "P0620": (150, 400), "P0621": (150, 400),
    "P0622": (150, 400), "P0638": (150, 450), "P0641": (100, 300), "P0642": (100, 300),
    "P0643": (100, 300), "P0650": (80, 200), "P0651": (100, 300), "P0685": (100, 300),
    "P0686": (100, 300), "P0687": (100, 300), "P0688": (100, 300), "P0690": (100, 300),
    "P0705": (100, 300), "P0715": (150, 400), "P0720": (150, 400), "P0730": (300, 1000),
    "P0740": (300, 1000), "P0750": (200, 800), "P0755": (200, 800), "P0760": (200, 800),
    "P0770": (200, 800), "P0780": (300, 1000), "P0790": (300, 1000), "P0805": (150, 400),
    "P0810": (150, 400), "P0815": (100, 300), "P0820": (100, 300), "P0830": (80, 250),
    "P0840": (150, 400), "P0850": (80, 250), "P0860": (200, 600), "P0870": (200, 600),
    "P0880": (200, 600), "P0890": (200, 600), "P0900": (200, 600), "P0910": (200, 600),
}
def cost_for(code):
    if code in COSTS:
        lo, hi = COSTS[code]
        return f"€{lo} - €{hi} (parts + labour, estimate)"
    return "Cost: Ask garage - manufacturer specific"

def danger_level(codes, warnings):
    red = {"P0300","P0301","P0302","P0303","P0304","P0420","P0562","P0335","P0340","P0299","P0087","P0401","P0016","P0606"}
    if any(c in red for c in codes) or "Oil pressure" in warnings or "Coolant temperature" in warnings:
        return "🔴 STOP - Do not drive, check immediately"
    if codes or warnings:
        return "🟡 GO TO GARAGE SOON - Drive carefully"
    return "🟢 SAFE - Monitor, no urgent fault"

def make_pdf(report):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, "GARAM AI MECHANIC", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 8, f"PROFESSIONAL WORKSHOP REPORT - v{VERSION}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, f"Generated: {report['generated']}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, f"Vehicle: {report['vehicle']}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, f"Symptom: {report['symptom']} | Timing: {report['timing']}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, f"Danger: {report.get('danger','')}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 10, "Fault Code Analysis", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    for item in report["fault_codes"]:
        pdf.multi_cell(0, 6, f"{item['code']} - {item['description']}\nCost: {item.get('cost','')}\nCauses: {', '.join(item['possible_causes'])}\nTests: {', '.join(item['tests'])}\n")
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 10, "Recommended Checks", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    for c in report["recommended_checks"]:
        pdf.cell(0, 6, f"- {c}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.multi_cell(0, 6, f"Notes: {report['technician_notes']}\n\n{report['disclaimer']}")
    return bytes(pdf.output())

# ---------------- OBD LIBRARY ----------------
OBD = {
    "P0100": {"name": "Mass Air Flow Circuit", "causes": ["MAF sensor fault", "Damaged wiring", "Poor connector", "Air intake problem"], "tests": ["Inspect MAF connector and wiring", "Check power and ground using OEM wiring data", "Inspect air intake pipes", "Compare live airflow with manufacturer specifications"]},
    "P0101": {"name": "Mass Air Flow Range/Performance", "causes": ["Dirty MAF", "Air leak", "Blocked air filter", "Incorrect airflow measurement"], "tests": ["Inspect air filter", "Inspect intake pipes", "Check for unmetered air", "Compare MAF readings with OEM data"]},
    "P0110": {"name": "Intake Air Temperature Sensor", "causes": ["IAT sensor failure", "Open circuit", "Short circuit", "Connector damage"], "tests": ["Compare cold-soak reading with ambient temperature", "Inspect sensor connector", "Check circuit using the correct wiring diagram"]},
    "P0115": {"name": "Coolant Temperature Sensor Circuit", "causes": ["ECT sensor fault", "Wiring damage", "Poor connection", "Coolant circulation problem"], "tests": ["Check coolant level when engine is cold", "Compare cold-soak temperature with ambient", "Inspect sensor wiring", "Check temperature readings while warming up"]},
    "P0128": {"name": "Coolant Temperature Below Thermostat Regulation", "causes": ["Thermostat stuck open", "Coolant temperature sensor error", "Low coolant"], "tests": ["Check coolant level when cold", "Monitor warm-up temperature", "Check thermostat operation using OEM procedure"]},
    "P0130": {"name": "Oxygen Sensor Circuit Bank 1 Sensor 1", "causes": ["Oxygen sensor fault", "Wiring damage", "Exhaust leak", "Heater circuit problem"], "tests": ["Inspect wiring", "Check exhaust leaks", "Test heater circuit", "Review sensor response using scan data"]},
    "P0171": {"name": "System Too Lean Bank 1", "causes": ["Vacuum leak", "Low fuel pressure", "MAF sensor error", "Injector restriction", "PCV leak"], "tests": ["Inspect vacuum and PCV hoses", "Check fuel trims", "Smoke-test intake system", "Check fuel pressure to OEM specifications", "Inspect MAF readings"]},
    "P0172": {"name": "System Too Rich Bank 1", "causes": ["Leaking injector", "Excess fuel pressure", "MAF error", "Purge valve fault"], "tests": ["Review fuel trims", "Check fuel pressure", "Inspect purge valve", "Check injector leakage"]},
    "P0170": {"name": "Fuel Trim Malfunction Bank 1", "causes": ["Vacuum leak", "MAF fault", "Fuel pressure fault"], "tests": ["Check fuel trims", "Inspect vacuum hoses", "Check MAF and fuel pressure"]},
    "P0174": {"name": "System Too Lean Bank 2", "causes": ["Vacuum leak Bank 2", "Low fuel pressure", "MAF error"], "tests": ["Inspect Bank 2 vacuum hoses", "Check fuel trims Bank 2", "Smoke test intake"]},
    "P0175": {"name": "System Too Rich Bank 2", "causes": ["Leaking injector Bank 2", "High fuel pressure", "MAF error"], "tests": ["Review fuel trims Bank 2", "Check fuel pressure", "Check injectors Bank 2"]},
    "P0201": {"name": "Injector Circuit Cylinder 1", "causes": ["Injector fault", "Connector damage", "Wiring fault", "Driver circuit issue"], "tests": ["Inspect injector connector", "Check wiring using OEM diagram", "Use approved injector circuit test equipment"]},
    "P0202": {"name": "Injector Circuit Cylinder 2", "causes": ["Injector fault", "Wiring fault", "Connector damage"], "tests": ["Inspect injector 2 connector", "Check wiring", "Test injector circuit"]},
    "P0203": {"name": "Injector Circuit Cylinder 3", "causes": ["Injector fault", "Wiring fault", "Connector damage"], "tests": ["Inspect injector 3 connector", "Check wiring", "Test injector circuit"]},
    "P0204": {"name": "Injector Circuit Cylinder 4", "causes": ["Injector fault", "Wiring fault", "Connector damage"], "tests": ["Inspect injector 4 connector", "Check wiring", "Test injector circuit"]},
    "P0300": {"name": "Random/Multiple Cylinder Misfire", "causes": ["Ignition problem", "Fuel delivery issue", "Vacuum leak", "Compression problem", "Timing problem"], "tests": ["Check misfire counters", "Inspect spark plugs and coils", "Check fuel delivery", "Check compression if needed", "Review fuel trims"]},
    "P0301": {"name": "Cylinder 1 Misfire", "causes": ["Spark plug", "Ignition coil", "Injector", "Compression issue"], "tests": ["Inspect cylinder 1 spark plug", "Check coil and connector", "Check injector operation", "Perform compression test if required"]},
    "P0302": {"name": "Cylinder 2 Misfire", "causes": ["Spark plug", "Ignition coil", "Injector", "Compression issue"], "tests": ["Inspect cylinder 2 plug/coil", "Check injector", "Compression test if needed"]},
    "P0303": {"name": "Cylinder 3 Misfire", "causes": ["Spark plug", "Ignition coil", "Injector", "Compression issue"], "tests": ["Inspect cylinder 3 plug/coil", "Check injector", "Compression test if needed"]},
    "P0304": {"name": "Cylinder 4 Misfire", "causes": ["Spark plug", "Ignition coil", "Injector", "Compression issue"], "tests": ["Inspect cylinder 4 plug/coil", "Check injector", "Compression test if needed"]},
    "P0325": {"name": "Knock Sensor Circuit", "causes": ["Knock sensor fault", "Damaged wiring", "Connector problem"], "tests": ["Inspect sensor wiring", "Check mounting", "Follow OEM electrical test procedure"]},
    "P0335": {"name": "Crankshaft Position Sensor Circuit", "causes": ["Crank sensor fault", "Wiring damage", "Reluctor issue", "Connector problem"], "tests": ["Check engine RPM while cranking", "Inspect sensor wiring", "Check signal using suitable test equipment"]},
    "P0340": {"name": "Camshaft Position Sensor Circuit", "causes": ["Cam sensor fault", "Wiring issue", "Timing problem", "Connector fault"], "tests": ["Check camshaft sensor connector", "Review cam/crank synchronization data", "Inspect mechanical timing if indicated"]},
    "P0016": {"name": "Crank/Cam Position Correlation", "causes": ["Timing chain stretch", "VVT fault", "Sensor fault"], "tests": ["Check cam/crank sync data", "Inspect timing per OEM", "Check VVT solenoid"]},
    "P0400": {"name": "EGR Flow Malfunction", "causes": ["EGR valve fault", "Blocked passages", "Control fault"], "tests": ["Inspect EGR valve", "Check passages", "Test control"]},
    "P0401": {"name": "EGR Flow Insufficient", "causes": ["Blocked EGR passages", "EGR valve fault", "Control circuit problem"], "tests": ["Inspect EGR passages", "Test valve operation", "Check feedback and control data"]},
    "P0402": {"name": "EGR Flow Excessive", "causes": ["EGR valve stuck open", "Control fault", "Carbon build-up"], "tests": ["Test EGR valve operation", "Check control signal", "Clean / inspect passages"]},
    "P0420": {"name": "Catalyst Efficiency Below Threshold", "causes": ["Catalyst deterioration", "Exhaust leak", "Oxygen sensor problem", "Engine misfire"], "tests": ["Resolve misfires first", "Check fuel mixture", "Inspect exhaust leaks", "Review oxygen sensor signals"]},
    "P0422": {"name": "Main Catalyst Efficiency Below Threshold Bank 1", "causes": ["Catalyst deterioration", "Exhaust leak", "O2 sensor fault"], "tests": ["Check misfires", "Inspect exhaust", "Review O2 signals"]},
    "P0430": {"name": "Catalyst Efficiency Below Threshold Bank 2", "causes": ["Catalyst deterioration Bank 2", "Exhaust leak", "O2 fault"], "tests": ["Check misfires Bank 2", "Inspect exhaust", "Review O2 signals"]},
    "P0440": {"name": "EVAP System Malfunction", "causes": ["EVAP leak", "Purge valve", "Vent valve", "Fuel cap"], "tests": ["Inspect fuel cap", "Inspect EVAP hoses", "Smoke test EVAP"]},
    "P0442": {"name": "EVAP Small Leak", "causes": ["Fuel cap seal", "EVAP hose leak", "Purge valve", "Vent valve"], "tests": ["Inspect fuel cap", "Inspect EVAP hoses", "Perform approved EVAP smoke test"]},
    "P0446": {"name": "EVAP Vent Control Circuit", "causes": ["Vent valve fault", "Wiring fault", "Blocked vent"], "tests": ["Test vent valve", "Check wiring", "Inspect vent filter"]},
    "P0455": {"name": "EVAP Large Leak", "causes": ["Disconnected hose", "Fuel cap problem", "Vent valve fault", "Tank leak"], "tests": ["Inspect EVAP connections", "Inspect fuel cap", "Perform approved smoke test"]},
    "P0456": {"name": "EVAP Very Small Leak", "causes": ["Fuel cap seal", "Small hose leak", "Purge valve"], "tests": ["Inspect fuel cap", "Smoke test EVAP", "Check purge valve"]},
    "P0463": {"name": "Fuel Level Sensor High Input", "causes": ["Fuel level sensor fault", "Wiring fault", "Cluster fault"], "tests": ["Check fuel gauge data", "Inspect sensor wiring", "Test fuel level sensor"]},
    "P0500": {"name": "Vehicle Speed Sensor", "causes": ["Speed sensor fault", "Wiring issue", "Tone ring damage"], "tests": ["Compare wheel speed readings", "Inspect sensor wiring", "Inspect tone ring"]},
    "P0501": {"name": "Vehicle Speed Sensor Range/Performance", "causes": ["Speed sensor fault", "Tone ring damage", "Wiring fault"], "tests": ["Compare speed readings", "Inspect tone ring", "Check wiring"]},
    "P0505": {"name": "Idle Control System Malfunction", "causes": ["Idle valve fault", "Vacuum leak", "Throttle body dirty"], "tests": ["Clean throttle body", "Check idle valve", "Inspect vacuum leaks"]},
    "P0507": {"name": "Idle RPM Higher Than Expected", "causes": ["Vacuum leak", "Idle valve fault", "Throttle fault"], "tests": ["Inspect vacuum hoses", "Check idle control", "Inspect throttle body"]},
    "P0560": {"name": "System Voltage Malfunction", "causes": ["Battery fault", "Alternator fault", "Wiring fault"], "tests": ["Test battery", "Test charging system", "Inspect wiring"]},
    "P0562": {"name": "System Voltage Low", "causes": ["Weak battery", "Alternator fault", "Poor ground", "Loose battery connection"], "tests": ["Test battery condition", "Test charging system under load", "Inspect terminals and grounds"]},
    "P0601": {"name": "ECU Memory Checksum Error", "causes": ["ECU internal fault", "Voltage spike", "Software fault"], "tests": ["Check battery voltage", "Check ECU power/ground", "Refer to OEM - do not DIY flash"]},
    "P0602": {"name": "ECU Programming Error", "causes": ["Incorrect programming", "ECU fault", "Voltage fault during programming"], "tests": ["Verify programming procedure", "Check battery voltage", "Refer to OEM"]},
    "P0603": {"name": "ECU Keep Alive Memory Error", "causes": ["Battery disconnect", "ECU fault", "Wiring fault"], "tests": ["Check battery connections", "Check ECU power supply", "Clear and re-scan"]},
    "P0604": {"name": "ECU RAM Error", "causes": ["ECU internal fault", "Voltage fault"], "tests": ["Check voltage and grounds", "Refer to OEM"]},
    "P0605": {"name": "ECU ROM Error", "causes": ["ECU internal fault", "Software fault"], "tests": ["Check voltage", "Refer to OEM - do not attempt DIY repair"]},
    "P0606": {"name": "ECU Processor Fault", "causes": ["ECU internal fault", "Voltage spike", "Corrupted software", "Poor ground"], "tests": ["Check battery voltage and grounds", "Clear and re-scan", "Check ECU power supply", "Refer to OEM - do not attempt DIY flash"]},
    "P0610": {"name": "ECU Vehicle Options Error", "causes": ["Wrong ECU coding", "Configuration fault"], "tests": ["Verify ECU coding", "Check configuration per OEM"]},
    "P0620": {"name": "Generator Control Circuit Malfunction", "causes": ["Alternator fault", "Wiring fault", "ECU control fault"], "tests": ["Test charging system", "Inspect alternator wiring", "Check ECU control"]},
    "P0621": {"name": "Generator Lamp L Circuit", "causes": ["Alternator fault", "Wiring fault", "Bulb / cluster fault"], "tests": ["Test charging system", "Check lamp circuit"]},
    "P0622": {"name": "Generator Field F Circuit", "causes": ["Alternator fault", "Wiring fault"], "tests": ["Test alternator", "Check field circuit wiring"]},
    "P0638": {"name": "Throttle Actuator Control Range", "causes": ["Throttle body fault", "Wiring fault", "ECU fault"], "tests": ["Inspect throttle body", "Check wiring", "Test actuator"]},
    "P0641": {"name": "Sensor Reference Voltage A Circuit Open", "causes": ["Wiring fault", "Sensor short", "ECU fault"], "tests": ["Check reference voltage", "Disconnect sensors one by one", "Inspect wiring"]},
    "P0642": {"name": "Sensor Reference Voltage A Low", "causes": ["Shorted sensor", "Wiring fault", "ECU fault"], "tests": ["Check 5V reference", "Disconnect sensors to isolate short"]},
    "P0643": {"name": "Sensor Reference Voltage A High", "causes": ["Wiring fault", "ECU fault"], "tests": ["Check reference voltage", "Inspect wiring"]},
    "P0650": {"name": "Malfunction Indicator Lamp Control", "causes": ["Lamp circuit fault", "ECU fault", "Cluster fault"], "tests": ["Check MIL circuit", "Scan ECU", "Check cluster"]},
    "P0651": {"name": "Sensor Reference Voltage B Circuit", "causes": ["Wiring fault", "Sensor fault"], "tests": ["Check reference voltage B", "Inspect wiring"]},
    "P0685": {"name": "ECM Power Relay Control Open", "causes": ["Relay fault", "Wiring fault", "ECU fault"], "tests": ["Test relay", "Check relay wiring", "Check ECU power"]},
    "P0686": {"name": "ECM Power Relay Control Low", "causes": ["Relay fault", "Wiring short", "ECU fault"], "tests": ["Test relay circuit", "Inspect wiring"]},
    "P0687": {"name": "ECM Power Relay Control High", "causes": ["Relay fault", "Wiring fault"], "tests": ["Test relay circuit", "Inspect wiring"]},
    "P0688": {"name": "ECM Power Relay Sense Circuit", "causes": ["Relay fault", "Wiring fault"], "tests": ["Check relay sense circuit", "Test relay"]},
    "P0690": {"name": "ECM Power Relay Sense High", "causes": ["Relay fault", "Wiring fault"], "tests": ["Check relay sense circuit"]},
    "P0700": {"name": "Transmission Control System Request", "causes": ["Transmission module fault stored", "Transmission electrical issue", "Transmission control problem"], "tests": ["Scan transmission module directly", "Retrieve manufacturer-specific codes", "Review transmission live data"]},
    "P0705": {"name": "Transmission Range Sensor Circuit", "causes": ["Range sensor fault", "Wiring fault", "Adjustment fault"], "tests": ["Check range sensor data", "Inspect wiring", "Adjust / replace sensor"]},
    "P0715": {"name": "Input/Turbine Speed Sensor Circuit", "causes": ["Speed sensor fault", "Wiring fault", "Transmission fault"], "tests": ["Check speed sensor data", "Inspect wiring", "Test sensor"]},
    "P0720": {"name": "Output Speed Sensor Circuit", "causes": ["Speed sensor fault", "Wiring fault"], "tests": ["Check output speed data", "Inspect wiring"]},
    "P0730": {"name": "Incorrect Gear Ratio", "causes": ["Transmission slip", "Solenoid fault", "Fluid fault"], "tests": ["Check fluid level per OEM", "Scan transmission", "Check solenoids"]},
    "P0740": {"name": "Torque Converter Clutch Circuit", "causes": ["TCC solenoid fault", "Wiring fault", "Converter fault"], "tests": ["Test TCC solenoid", "Check fluid", "Scan transmission"]},
    "P0750": {"name": "Shift Solenoid A Malfunction", "causes": ["Solenoid fault", "Wiring fault", "Transmission fault"], "tests": ["Test solenoid A", "Check wiring", "Check fluid"]},
    "P0755": {"name": "Shift Solenoid B Malfunction", "causes": ["Solenoid fault", "Wiring fault"], "tests": ["Test solenoid B", "Check wiring"]},
    "P0760": {"name": "Shift Solenoid C Malfunction", "causes": ["Solenoid fault", "Wiring fault"], "tests": ["Test solenoid C", "Check wiring"]},
    "P0770": {"name": "Shift Solenoid E Malfunction", "causes": ["Solenoid fault", "Wiring fault"], "tests": ["Test solenoid E", "Check wiring"]},
    "P0780": {"name": "Shift Malfunction", "causes": ["Solenoid fault", "Transmission fault", "Fluid fault"], "tests": ["Scan transmission", "Check fluid", "Test solenoids"]},
    "P0299": {"name": "Turbo/Supercharger Underboost", "causes": ["Boost leak", "Turbo actuator fault", "Wastegate stuck", "Blocked intake"], "tests": ["Inspect boost pipes and intercooler", "Check actuator movement", "Check boost pressure vs OEM spec", "Scan turbo control data"]},
    "P2002": {"name": "DPF Efficiency Below Threshold", "causes": ["DPF blocked / soot load", "Failed regeneration", "Sensor fault", "Short trips"], "tests": ["Check soot load and differential pressure", "Attempt forced regeneration per OEM", "Check temperature sensors", "Inspect for oil dilution"]},
    "P0087": {"name": "Fuel Rail Pressure Too Low", "causes": ["Fuel pump fault", "Blocked filter", "Leaking injector", "Pressure regulator"], "tests": ["Check fuel pressure live data", "Inspect filter and pump", "Check for leaks", "Test pressure regulator"]},
    "P2459": {"name": "DPF Regeneration Frequency", "causes": ["Frequent short trips", "DPF loading", "Sensor fault"], "tests": ["Review driving pattern", "Check DPF data", "Perform regeneration per OEM"]},
    "P0790": {"name": "Normal/Performance Switch Circuit", "causes": ["Switch fault", "Wiring fault"], "tests": ["Test switch", "Check wiring"]},
    "P0805": {"name": "Clutch Position Sensor Circuit", "causes": ["Clutch sensor fault", "Wiring fault"], "tests": ["Test clutch sensor", "Check wiring"]},
    "P0810": {"name": "Clutch Position Control Error", "causes": ["Clutch actuator fault", "Sensor fault"], "tests": ["Check clutch data", "Test actuator"]},
    "P0815": {"name": "Upshift Switch Circuit", "causes": ["Switch fault", "Wiring fault"], "tests": ["Test switch", "Check wiring"]},
    "P0820": {"name": "Gear Lever Position Sensor", "causes": ["Sensor fault", "Wiring fault"], "tests": ["Check gear position data", "Inspect wiring"]},
    "P0830": {"name": "Clutch Pedal Switch A Circuit", "causes": ["Switch fault", "Wiring fault"], "tests": ["Test clutch switch", "Check wiring"]},
    "P0840": {"name": "Transmission Fluid Pressure Sensor", "causes": ["Pressure sensor fault", "Wiring fault", "Fluid fault"], "tests": ["Check pressure data", "Inspect wiring", "Check fluid"]},
    "P0850": {"name": "Park/Neutral Switch Input", "causes": ["Switch fault", "Wiring fault"], "tests": ["Test P/N switch", "Check wiring"]},
    "P0860": {"name": "Gear Shift Module Communication", "causes": ["Module fault", "CAN fault", "Wiring fault"], "tests": ["Check CAN", "Scan gear module", "Inspect wiring"]},
    "P0870": {"name": "Transmission Fluid Pressure Sensor C", "causes": ["Sensor fault", "Wiring fault"], "tests": ["Check pressure sensor C", "Inspect wiring"]},
    "P0880": {"name": "TCM Power Input Signal", "causes": ["TCM power fault", "Relay fault", "Wiring fault"], "tests": ["Check TCM power", "Test relay", "Inspect wiring"]},
    "P0890": {"name": "TCM Power Relay Sense Low", "causes": ["Relay fault", "Wiring fault"], "tests": ["Check TCM relay", "Inspect wiring"]},
    "P0900": {"name": "Clutch Actuator Circuit Open", "causes": ["Actuator fault", "Wiring fault"], "tests": ["Test clutch actuator", "Check wiring"]},
    "P0910": {"name": "Gate Select Actuator Circuit", "causes": ["Actuator fault", "Wiring fault"], "tests": ["Test gate actuator", "Check wiring"]},
}

SYMPTOMS = {
    "Engine will not start": ["Check battery condition and cranking speed", "Check fuel supply and pressure", "Check crankshaft RPM signal while cranking", "Check ignition and injection commands using approved tools", "Check compression and mechanical timing if necessary"],
    "Rough idle": ["Scan all available control modules", "Review fuel trims", "Inspect vacuum and PCV hoses", "Check misfire counters", "Check ignition and compression if indicated"],
    "Overheating": ["Stop engine if temperature is unsafe", "Allow engine to cool completely before checking coolant", "Inspect coolant leaks", "Check radiator fan operation", "Check thermostat and water pump using OEM procedure"],
    "Poor acceleration": ["Scan for stored and pending codes", "Review throttle and airflow data", "Check fuel delivery", "Inspect intake and boost leaks", "Check transmission faults if applicable"],
    "Excessive fuel consumption": ["Review fuel trims", "Check coolant temperature readings", "Inspect MAF/MAP data", "Check oxygen sensor operation", "Inspect injectors and purge system"],
    "Battery / charging warning": ["Test battery condition", "Measure charging performance under load", "Check voltage drop on cables", "Inspect alternator connections", "Scan charging management modules"],
    "Brake warning": ["Do not drive if braking performance is impaired", "Check brake fluid only using safe procedures", "Inspect for visible leaks", "Scan ABS module", "Inspect brakes using approved procedures"],
    "Transmission slipping": ["Scan transmission control module", "Review transmission temperature and speed data", "Inspect for fluid leaks", "Check fluid using manufacturer procedure", "Investigate wiring and sensor faults"],
    "Turbo / no power": ["Inspect boost pipes for leaks", "Check turbo actuator", "Scan for P0299", "Check DPF soot load", "Check air filter and intake"],
    "DPF warning": ["Check DPF soot load", "Check driving pattern - needs highway drive", "Check differential pressure sensor", "Attempt regeneration per OEM", "Check for oil dilution"],
}
PID_GUIDE = {
    "Engine RPM": "Warm idle is often around 600-1000 RPM, but specifications vary.",
    "Coolant Temperature": "Many engines operate around 80-105C when warm. Verify OEM limits.",
    "Intake Air Temperature": "After cold soak, compare with ambient temperature.",
    "Short Term Fuel Trim": "Large persistent corrections require investigation.",
    "Long Term Fuel Trim": "Persistent correction around +-10% can justify further checks.",
    "MAF": "Interpret according to engine size, load and OEM specifications.",
    "MAP": "Compare key-on engine-off reading with local barometric pressure.",
    "Control Module Voltage": "Low voltage can cause misleading faults.",
    "Throttle Position": "Compare commanded and actual values.",
    "Vehicle Speed": "Compare with wheel-speed sensor readings.",
    "DPF Soot Load": "High soot load needs regeneration - do not ignore DPF light.",
    "Boost Pressure": "Compare actual vs requested boost - leak if low under load.",
}

if "report" not in st.session_state:
    st.session_state.report = None
if "history" not in st.session_state:
    st.session_state.history = []
if "tests" not in st.session_state:
    st.session_state.tests = []
if "workshop" not in st.session_state:
    st.session_state.workshop = []
if "obd_conn" not in st.session_state:
    st.session_state.obd_conn = None
if "obd_data" not in st.session_state:
    st.session_state.obd_data = None

def validate_vin(vin):
    vin = vin.strip().upper()
    if not vin:
        return None, "No VIN supplied."
    if not re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", vin):
        return False, "VIN format invalid. 17 chars, excludes I, O, Q."
    return True, "VIN format accepted."

def create_report(vehicle, symptom, timing, warnings, codes, notes, checks, danger):
    return {"application": "GARAM AI MECHANIC", "version": VERSION, "generated": datetime.now().isoformat(timespec="seconds"), "vehicle": vehicle, "symptom": symptom, "timing": timing, "warning_lights": warnings, "fault_codes": codes, "technician_notes": notes, "recommended_checks": checks, "danger": danger, "disclaimer": "Offline diagnostic decision-support only. Possible causes are not confirmed faults. Verify all procedures, specifications, wiring and repair decisions using manufacturer service information."}

# ---------------- SIDEBAR ----------------
st.sidebar.title("🔧 GARAM AI")
st.sidebar.caption(f"PRO WORKSHOP - v{VERSION}")
st.sidebar.subheader("👤 Customer")
cust_name = st.sidebar.text_input("Customer name")
cust_phone = st.sidebar.text_input("Customer phone")
if st.sidebar.button("Save Customer"):
    if cust_name:
        conn.execute("INSERT INTO customers (name, phone, created) VALUES (?,?,?)", (cust_name, cust_phone, datetime.now().isoformat(timespec="minutes")))
        conn.commit(); st.sidebar.success(f"Saved {cust_name}")
    else:
        st.sidebar.warning("Enter name first")
try:
    cust_rows = conn.execute("SELECT name FROM customers ORDER BY id DESC LIMIT 5").fetchall()
    if cust_rows:
        st.sidebar.caption("Recent: " + ", ".join([r[0] for r in cust_rows]))
except Exception:
    pass
st.sidebar.divider()
st.sidebar.subheader("🚗 Vehicle")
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
if st.sidebar.button("💾 Save Vehicle to Database"):
    conn.execute("INSERT INTO vehicles (make, model, year, engine, fuel, mileage, vin, created) VALUES (?,?,?,?,?,?,?,?)", (make, model, int(year), engine, fuel, int(mileage), vin.upper() if vin else "", datetime.now().isoformat(timespec="minutes")))
    conn.commit(); st.sidebar.success("Vehicle saved - permanent")
if vin:
    hist = conn.execute("SELECT date, symptom, codes FROM diagnoses WHERE vin=? ORDER BY id DESC LIMIT 5", (vin.upper(),)).fetchall()
    if hist:
        st.sidebar.subheader("📜 History for this VIN")
        for h in hist:
            st.sidebar.caption(f"{h[0]} - {h[1]} - {h[2]}")

st.title("🔧 GARAM AI MECHANIC")
st.subheader("PROFESSIONAL WORKSHOP EDITION — v12.0 FULL")
st.caption("Version 12.0 | Real OBD + Customers + Costs + SQLite + PDF | Offline decision-support")

tabs = st.tabs(["Diagnosis", "OBD-II Library", "🔌 Live OBD Connection", "Live Data CSV", "Guided Tests", "Wiring Tests", "Service Planner", "ECU Support", "Customers & DB", "Reports"])

# TAB 1 DIAGNOSIS
with tabs[0]:
    st.header("Advanced vehicle diagnosis")
    col1, col2 = st.columns(2)
    with col1:
        symptom = st.selectbox("Main vehicle problem", list(SYMPTOMS.keys()) + ["Other"])
        timing = st.selectbox("When does the problem happen?", ["All the time", "Cold start", "When warm", "At idle", "Under acceleration", "At cruising speed", "Intermittently"])
    with col2:
        warnings = st.multiselect("Warning lights", ["Check engine", "Oil pressure", "Coolant temperature", "Battery", "ABS", "Airbag", "Transmission", "DPF", "Glow plug", "Other"])
        codes_input = st.text_area("OBD-II fault codes", placeholder="Example: P0301, P0171, P0299")
    notes = st.text_area("Technician observations", placeholder="Noise, smell, recent repairs, driving conditions...")
    if st.button("RUN PRO DIAGNOSIS", type="primary", use_container_width=True):
        codes = sorted(set(re.findall(r"[PBCU][0-9A-F]{4}", codes_input.upper())))
        code_results = []
        for code in codes:
            if code in OBD:
                d = OBD[code]
                code_results.append({"code": code, "description": d["name"], "possible_causes": d["causes"], "tests": d["tests"], "cost": cost_for(code)})
            else:
                code_results.append({"code": code, "description": "Not found in built-in code library", "possible_causes": ["Manufacturer-specific or unsupported code"], "tests": ["Read exact definition using vehicle-specific service data", "Check freeze-frame information", "Scan the relevant control module"], "cost": cost_for(code)})
        checks = SYMPTOMS.get(symptom, ["Record exact operating conditions", "Scan all modules", "Inspect power, grounds and connectors", "Review live data", "Compare measurements with OEM specs"])
        vehicle = {"make": make, "model": model, "year": int(year), "engine": engine, "fuel": fuel, "mileage_km": int(mileage), "VIN": vin or "Not supplied", "customer": cust_name or "Walk-in"}
        danger = danger_level(codes, warnings)
        st.session_state.report = create_report(vehicle, symptom, timing, warnings, code_results, notes, checks, danger)
        conn.execute("INSERT INTO diagnoses (vin, vehicle, symptom, codes, date, report_json) VALUES (?,?,?,?,?,?)", (vin.upper() if vin else "", f"{make} {model}", symptom, ", ".join(codes) or "None", datetime.now().strftime("%Y-%m-%d %H:%M"), json.dumps(st.session_state.report, ensure_ascii=False)))
        conn.commit()
    if st.session_state.report:
        report = st.session_state.report
        st.success("Diagnostic report generated + saved to database.")
        st.error(report.get("danger", "")) if "STOP" in report.get("danger", "") else st.warning(report.get("danger", ""))
        st.write("### Vehicle"); st.json(report["vehicle"])
        st.write("### Main symptom"); st.write(report["symptom"]); st.write("Occurrence:", report["timing"])
        st.write("### Fault code analysis + Cost")
        total_lo = 0; total_hi = 0
        if report["fault_codes"]:
            for item in report["fault_codes"]:
                with st.expander(f"{item['code']} - {item['description']}", expanded=True):
                    st.write(f"**💶 Estimated Cost: {item.get('cost','')}**")
                    st.write("**Possible causes**")
                    for c in item["possible_causes"]:
                        st.write("- " + c)
                    st.write("**Recommended tests**")
                    for t in item["tests"]:
                        st.write("- " + t)
                    m = re.findall(r"€(\d+)", item.get("cost",""))
                    if len(m) >= 2:
                        total_lo += int(m[0]); total_hi += int(m[1])
            if total_lo > 0:
                st.metric("Total Estimated Repair Cost", f"€{total_lo} - €{total_hi}")
        else:
            st.info("No fault codes were entered.")
        st.write("### Guided diagnostic sequence")
        for n, chk in enumerate(report["recommended_checks"], 1):
            st.write(f"{n}. {chk}")
        st.warning("Do not replace a component based only on a fault code. Confirm through testing.")

# TAB 2 OBD LIBRARY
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
            st.write("**Possible causes**")
            for c in data["causes"]:
                st.write("- " + c)
            st.write("**Diagnostic steps**")
            for t in data["tests"]:
                st.write("- " + t)
    st.caption(f"{len(results)} matching codes from {len(OBD)}-code database. Full professional scanners have 10000+ - this is your expandable base.")

# TAB 3 REAL OBD CONNECTION
with tabs[2]:
    st.header("🔌 Live OBD Connection - Real Car")
    if not HAS_OBD:
        st.error("OBD library not installed on this server. On Windows install: pip install obd pyserial")
        st.info("On Render this tab cannot connect - Render has no car. Use Windows laptop + ELM327.")
    else:
        st.success("OBD library ready.")
        st.write("1. Plug ELM327 into car OBD port (under steering wheel)")
        st.write("2. Ignition ON - engine can be ON for live data")
        st.write("3. Bluetooth pair on Windows - PIN 1234 or 0000 - note COM port")
        st.write("4. Enter COM port below and Connect")
    port_input = st.text_input("COM Port (Windows) - Example COM5, COM7", placeholder="COM5")
    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("🔌 CONNECT TO CAR", type="primary"):
            if not HAS_OBD:
                st.error("Install obd library on Windows first")
            elif not port_input:
                st.error("Enter COM port - Example COM5")
            else:
                try:
                    with st.spinner(f"Connecting to {port_input}... Make sure ignition is ON"):
                        connection = obd.OBD(port_input, baudrate=38400, fast=False, timeout=10)
                        if connection.is_connected():
                            st.session_state.obd_conn = True
                            st.success(f"✅ CONNECTED! Protocol: {connection.protocol_name()}")
                            st.session_state._obd_obj = connection
                        else:
                            st.error("❌ Not connected - Check: Adapter plugged? Ignition ON? Bluetooth paired? Correct COM port?")
                except Exception as e:
                    st.error(f"Connection failed: {e} - Try another COM port or re-pair Bluetooth")
    with col_b:
        if st.button("🔄 READ CODES + LIVE DATA FROM CAR"):
            if not HAS_OBD or not st.session_state.get("_obd_obj"):
                st.warning("Connect first using button on left")
            else:
                try:
                    connection = st.session_state._obd_obj
                    dtc = connection.query(obd.commands.GET_DTC)
                    codes_list = []
                    if dtc and dtc.value:
                        codes_list = [str(c[0]) if isinstance(c, tuple) else str(c) for c in dtc.value]
                        st.error(f"Fault codes from car: {', '.join(codes_list)}")
                    else:
                        st.success("No fault codes stored in car ✅")
                    data = {}
                    for label, cmd in [("RPM", obd.commands.RPM), ("Coolant", obd.commands.COOLANT_TEMP), ("Speed", obd.commands.SPEED), ("Short Fuel Trim", obd.commands.SHORT_FUEL_TRIM_1), ("Long Fuel Trim", obd.commands.LONG_FUEL_TRIM_1), ("MAF", obd.commands.MAF), ("Throttle", obd.commands.THROTTLE_POS), ("Voltage", obd.commands.ELM_VOLTAGE)]:
                        try:
                            r = connection.query(cmd)
                            data[label] = str(r.value) if r and r.value is not None else "No data"
                        except Exception:
                            data[label] = "No data"
                    st.session_state.obd_data = data
                    st.write("### Live Data From Your Car")
                    st.json(data)
                    # Save log
                    conn.execute("INSERT INTO obd_logs (vin, rpm, coolant, speed, fuel_trim, voltage, codes, date) VALUES (?,?,?,?,?,?,?,?)", (vin.upper() if vin else "", data.get("RPM",""), data.get("Coolant",""), data.get("Speed",""), data.get("Short Fuel Trim",""), data.get("Voltage",""), ", ".join(codes_list), datetime.now().isoformat(timespec="minutes")))
                    conn.commit()
                    st.success("Live OBD log saved to database")
                    # Alerts
                    try:
                        if "degC" in data.get("Coolant",""):
                            temp = float(re.findall(r"[\d.]+", data["Coolant"])[0])
                            if temp > 110:
                                st.error(f"⚠️ OVERHEATING: Coolant {temp}C - STOP ENGINE")
                    except Exception:
                        pass
                    # Auto-fill codes into Diagnosis tab
                    if codes_list:
                        st.info(f"Copy these codes to Diagnosis tab: {', '.join(codes_list)}")
                except Exception as e:
                    st.error(f"Read failed: {e}")
    if st.button("🧹 CLEAR FAULT CODES FROM CAR - DANGER"):
        st.warning("Only clear AFTER repair. Clearing does not fix the fault - it will return if fault remains. Use your scan tool or confirm below.")
        if st.button("YES, I REPAIRED IT - CLEAR NOW"):
            try:
                connection = st.session_state.get("_obd_obj")
                if connection:
                    connection.query(obd.commands.CLEAR_DTC)
                    st.success("Codes cleared - rescan to confirm")
                else:
                    st.warning("Connect first")
            except Exception as e:
                st.error(str(e))
    st.subheader("OBD Logs History")
    try:
        st.dataframe(pd.read_sql("SELECT * FROM obd_logs ORDER BY id DESC LIMIT 20", conn), use_container_width=True)
    except Exception:
        pass

# TAB 4 LIVE DATA CSV
with tabs[3]:
    st.header("Live OBD data analysis - CSV")
    st.write("Export live sensor data from your scanner as CSV and upload here.")
    uploaded = st.file_uploader("Upload live-data CSV", type=["csv"])
    if uploaded:
        try:
            df = pd.read_csv(uploaded)
            st.write("### Data preview"); st.dataframe(df.head(300), use_container_width=True)
            numeric_columns = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
            if numeric_columns:
                selected = st.multiselect("Select sensor readings", numeric_columns, default=numeric_columns[:5])
                summary = {}
                for column in selected:
                    values = pd.to_numeric(df[column], errors="coerce").dropna()
                    if len(values):
                        summary[column] = {"minimum": round(float(values.min()), 3), "maximum": round(float(values.max()), 3), "average": round(float(values.mean()), 3), "latest": round(float(values.iloc[-1]), 3)}
                        st.write(f"**{column}** - Min: {values.min():.2f}, Max: {values.max():.2f}, Average: {values.mean():.2f}, Latest: {values.iloc[-1]:.2f}")
                if selected:
                    chart_column = st.selectbox("Choose a sensor to plot", selected)
                    st.line_chart(pd.to_numeric(df[chart_column], errors="coerce").dropna())
                if st.button("Attach live-data summary to report"):
                    if st.session_state.report:
                        st.session_state.report["live_data_summary"] = summary
                        st.success("Attached.")
                    else:
                        st.warning("Run a diagnosis first")
            else:
                st.warning("No numeric columns detected.")
        except Exception as e:
            st.error(f"Could not read CSV: {e}")
    st.subheader("PID interpretation reference")
    for pid, meaning in PID_GUIDE.items():
        st.write(f"**{pid}:** {meaning}")

# TAB 5 GUIDED TESTS
with tabs[4]:
    st.header("Guided fault-isolation procedures")
    test_type = st.selectbox("Choose a diagnostic procedure", ["No-start diagnosis", "Lean mixture diagnosis", "Misfire diagnosis", "Overheating diagnosis", "Charging system diagnosis", "Parasitic battery drain", "Turbo / Boost diagnosis", "DPF diagnosis"])
    test_plans = {
        "No-start diagnosis": ["Test battery condition and cranking voltage.", "Confirm engine cranking speed.", "Check whether scan tool sees engine RPM.", "Check fuel delivery using approved equipment.", "Check ignition and injection commands safely.", "Check compression and mechanical timing if required."],
        "Lean mixture diagnosis": ["Record fuel trims at warm idle.", "Compare fuel trims at steady raised RPM.", "Inspect vacuum and PCV hoses.", "Check for unmetered air with approved smoke test.", "Review MAF/MAP readings.", "Check fuel pressure against OEM specs."],
        "Misfire diagnosis": ["Identify affected cylinder using misfire counters.", "Inspect spark plug and ignition coil.", "Check injector operation.", "Inspect intake leaks.", "Perform compression or leak-down test if required.", "Resolve root cause before condemning catalyst."],
        "Overheating diagnosis": ["Stop engine if overheating.", "Never remove hot pressurized coolant cap.", "Check coolant level when completely cold.", "Inspect for leaks.", "Check radiator fan operation.", "Test thermostat and water pump using OEM procedures."],
        "Charging system diagnosis": ["Test battery state of health.", "Measure charging performance under load.", "Inspect alternator connections.", "Perform positive and ground-side voltage-drop tests.", "Inspect belt and tensioner.", "Scan charging management modules if fitted."],
        "Parasitic battery drain": ["Fully charge and test battery.", "Allow vehicle modules to enter sleep mode.", "Measure current with suitable equipment.", "Never crank engine with meter connected in series.", "Isolate circuits using approved method.", "Repeat measurement after repair."],
        "Turbo / Boost diagnosis": ["Inspect boost pipes and intercooler for leaks.", "Check turbo actuator movement.", "Compare actual vs requested boost.", "Check air filter and intake.", "Scan for P0299 / boost codes.", "Check DPF back-pressure if diesel."],
        "DPF diagnosis": ["Check DPF soot load and differential pressure.", "Review driving pattern - short trips block DPF.", "Check DPF temperature sensors.", "Attempt regeneration per OEM only.", "Check for oil dilution.", "Do not force regeneration if faults present."],
    }
    st.write("### Diagnostic sequence")
    for i, step in enumerate(test_plans[test_type], 1):
        st.checkbox(f"{i}. {step}", key=f"test_{test_type}_{i}")

# TAB 6 WIRING
with tabs[5]:
    st.header("Electrical and sensor testing worksheet")
    st.warning("No vehicle-specific wiring diagrams or ECU pinouts embedded. Never guess pin numbers.")
    component = st.selectbox("Component", ["MAF sensor", "MAP sensor", "Coolant temperature sensor", "Crankshaft position sensor", "Camshaft position sensor", "Oxygen sensor", "Fuel injector", "Ignition coil", "Wheel speed sensor", "Alternator", "Turbo actuator", "DPF pressure sensor", "Other"])
    circuit = st.selectbox("Circuit being tested", ["Power / reference", "Ground", "Signal", "Heater", "CAN communication", "Continuity"])
    instrument = st.selectbox("Testing instrument", ["Digital multimeter", "Oscilloscope", "Current clamp", "Scan tool", "Other"])
    expected = st.text_input("Expected value from service manual")
    measured = st.text_input("Measured value")
    result = st.selectbox("Test result", ["Not tested", "Pass", "Fail", "Inconclusive"])
    test_notes = st.text_area("Technician test notes")
    if st.button("SAVE TEST RESULT"):
        entry = {"component": component, "circuit": circuit, "instrument": instrument, "expected": expected, "measured": measured, "result": result, "notes": test_notes, "time": datetime.now().isoformat(timespec="minutes")}
        conn.execute("INSERT INTO tests (component, circuit, instrument, expected, measured, result, notes, time) VALUES (?,?,?,?,?,?,?,?)", (component, circuit, instrument, expected, measured, result, test_notes, entry["time"]))
        conn.commit(); st.success("Test saved to database - permanent.")
    try:
        db_tests = pd.read_sql("SELECT * FROM tests ORDER BY id DESC LIMIT 50", conn)
        if not db_tests.empty:
            st.subheader("Saved test results (Database)"); st.dataframe(db_tests, use_container_width=True)
    except Exception:
        pass

# TAB 7 SERVICE PLANNER
with tabs[6]:
    st.header("Preventive maintenance planner")
    interval = st.number_input("Service interval (km)", min_value=1000, max_value=50000, value=10000, step=1000)
    last_service = st.number_input("Mileage at last service", min_value=0, max_value=2000000, value=max(0, int(mileage) - int(interval)), step=500)
    next_service = last_service + interval
    remaining = next_service - int(mileage)
    c1, c2, c3 = st.columns(3)
    c1.metric("Next service", f"{next_service:,} km"); c2.metric("Distance remaining", f"{remaining:,} km"); c3.metric("Status", "DUE / OVERDUE" if remaining <= 0 else "UPCOMING")
    st.subheader("Maintenance checklist")
    for item in ["Engine oil and filter", "Air filter", "Cabin filter", "Brake fluid", "Coolant", "Brake pads and discs", "Tyres and tyre pressure", "Drive belts", "Battery and charging system", "Transmission service", "Timing belt/chain schedule", "DPF / AdBlue system if fitted"]:
        st.checkbox(item, key="maintenance_" + item)

# TAB 8 ECU + JOBS
with tabs[7]:
    st.header("ECU diagnostic and workshop support")
    st.info("This version supports diagnostic planning and documentation. It does NOT flash, unlock, clone or program ECUs. Flashing requires OEM software + hardware + license.")
    st.subheader("ECU readiness checklist")
    for item in ["Identify exact ECU/module part number", "Record ECU software identification", "Save complete pre-repair scan", "Test battery and charging system", "Obtain correct OEM programming procedure", "Use authorized programming files and equipment", "Confirm legal authorization and vehicle ownership", "Back up configuration where supported", "Follow manufacturer recovery instructions", "Perform post-programming scan and verification"]:
        st.checkbox(item, key="ecu_" + item)
    st.subheader("Workshop job record + Cost")
    job_number = st.text_input("Job / work order number")
    technician = st.text_input("Technician name")
    job_cost = st.number_input("Job cost (€)", min_value=0, value=0)
    customer_concern = st.text_area("Customer complaint")
    repairs = st.text_area("Repair work performed")
    verification = st.text_area("Post-repair verification")
    if st.button("SAVE WORKSHOP RECORD"):
        conn.execute("INSERT INTO jobs (job_number, technician, concern, repairs, verification, date, cost) VALUES (?,?,?,?,?,?,?)", (job_number, technician, customer_concern, repairs, verification, datetime.now().isoformat(timespec="minutes"), float(job_cost)))
        conn.commit(); st.success("Workshop record saved - permanent.")
    try:
        db_jobs = pd.read_sql("SELECT * FROM jobs ORDER BY id DESC LIMIT 50", conn)
        if not db_jobs.empty:
            st.dataframe(db_jobs, use_container_width=True)
            st.metric("Total Jobs Revenue", f"€{db_jobs['cost'].sum():.2f}" if "cost" in db_jobs.columns else "€0")
    except Exception:
        pass

# TAB 9 CUSTOMERS & DB
with tabs[8]:
    st.header("Customers & Database - Backup / Restore")
    st.write("On Render database resets on redeploy. On Windows desktop it stays forever - same file garam.db")
    try:
        st.subheader("Customers"); st.dataframe(pd.read_sql("SELECT * FROM customers ORDER BY id DESC", conn), use_container_width=True)
        st.subheader("Vehicles"); st.dataframe(pd.read_sql("SELECT * FROM vehicles ORDER BY id DESC", conn), use_container_width=True)
        st.subheader("All Diagnoses"); st.dataframe(pd.read_sql("SELECT id, date, vin, vehicle, symptom, codes FROM diagnoses ORDER BY id DESC", conn), use_container_width=True)
    except Exception as e:
        st.error(str(e))
    st.divider(); st.subheader("Backup")
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "rb") as f:
            st.download_button("⬇️ DOWNLOAD DATABASE BACKUP (garam.db)", f.read(), file_name="garam.db", mime="application/octet-stream")
    st.caption("Save this file. To restore on Windows, put garam.db next to app.py and restart.")
    if st.button("🗑️ Clear All Database (Danger)"):
        conn.execute("DELETE FROM customers"); conn.execute("DELETE FROM vehicles"); conn.execute("DELETE FROM diagnoses"); conn.execute("DELETE FROM tests"); conn.execute("DELETE FROM jobs"); conn.execute("DELETE FROM obd_logs"); conn.commit(); st.success("Database cleared"); st.rerun()

# TAB 10 REPORTS
with tabs[9]:
    st.header("Diagnostic reports and workshop history")
    if st.session_state.report:
        report = st.session_state.report
        st.download_button("DOWNLOAD JSON REPORT", json.dumps(report, indent=4, ensure_ascii=False), file_name="garam_diagnostic_report.json", mime="application/json")
        if HAS_PDF:
            try:
                st.download_button("📄 DOWNLOAD PROFESSIONAL PDF REPORT", make_pdf(report), file_name="garam_diagnostic_report.pdf", mime="application/pdf")
            except Exception as e:
                st.warning(f"PDF error: {e}")
        else:
            st.warning("Install fpdf2 for PDF")
        text_report = []
        text_report.append("GARAM AI MECHANIC"); text_report.append("PROFESSIONAL WORKSHOP REPORT"); text_report.append("=" * 45)
        text_report.append(f"Generated: {report['generated']}"); text_report.append(f"Vehicle: {report['vehicle']}"); text_report.append(f"Symptom: {report['symptom']}"); text_report.append(f"Timing: {report['timing']}"); text_report.append(f"Danger: {report.get('danger','')}"); text_report.append(f"Warning lights: {report['warning_lights']}"); text_report.append(""); text_report.append("FAULT CODE ANALYSIS")
        for item in report["fault_codes"]:
            text_report.append(f"{item['code']} - {item['description']} - Cost: {item.get('cost','')}"); text_report.append(f"Causes: {item['possible_causes']}"); text_report.append(f"Tests: {item['tests']}"); text_report.append("")
        text_report.append("RECOMMENDED CHECKS")
        for chk in report["recommended_checks"]:
            text_report.append("- " + chk)
        text_report.append(""); text_report.append("TECHNICIAN NOTES"); text_report.append(report["technician_notes"]); text_report.append(""); text_report.append(report["disclaimer"])
        st.download_button("DOWNLOAD TXT REPORT", "\n".join(text_report), file_name="garam_diagnostic_report.txt", mime="text/plain")
    else:
        st.info("Run a diagnosis to generate a report.")
    st.subheader("Diagnosis history (Database)")
    try:
        st.dataframe(pd.read_sql("SELECT date, vin, vehicle, symptom, codes FROM diagnoses ORDER BY id DESC LIMIT 100", conn), use_container_width=True)
    except Exception:
        pass
    st.subheader("Export tests")
    try:
        tdf = pd.read_sql("SELECT * FROM tests", conn)
        if not tdf.empty:
            st.download_button("DOWNLOAD TESTS CSV", tdf.to_csv(index=False), file_name="garam_electrical_tests.csv", mime="text/csv")
    except Exception:
        pass
    st.subheader("Export jobs")
    try:
        jdf = pd.read_sql("SELECT * FROM jobs", conn)
        if not jdf.empty:
            st.download_button("DOWNLOAD JOBS CSV", jdf.to_csv(index=False), file_name="garam_workshop_records.csv", mime="text/csv")
    except Exception:
        pass
    if st.button("CLEAR SESSION DATA"):
        for k in ["report", "history", "tests", "workshop"]:
            st.session_state.pop(k, None)
        st.rerun()

st.divider()
st.caption("GARAM AI MECHANIC PRO v12.0 FULL - Offline decision-support. Does not replace technicians, OEM data, approved equipment or safety procedures. ECU flashing requires OEM hardware + software + license - this app prepares, it does not flash.")
