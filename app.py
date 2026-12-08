
import streamlit as st
import pandas as pd
import json
import re
from datetime import datetime, date

# ==========================================================
# GARAM AI MECHANIC — LEVEL 10 OFFLINE WORKSHOP EDITION
# Version 10.0
# No external AI, APIs, cloud services or internet required.
# ==========================================================

st.set_page_config(
    page_title="GARAM AI MECHANIC L10",
    page_icon="🔧",
    layout="wide"
)

VERSION = "10.0"

# ----------------------- STYLE -----------------------------

st.markdown("""
<style>
.stApp {
    background: #0b1017;
    color: #e8edf2;
}
section[data-testid="stSidebar"] {
    background: #111a25;
}
h1, h2, h3 {
    color: #f2b84b;
}
div[data-testid="stMetric"] {
    background: #131e2b;
    padding: 12px;
    border-radius: 10px;
}
.stButton>button {
    border: 1px solid #d59b32;
    border-radius: 8px;
}
</style>
""", unsafe_allow_html=True)

# ----------------------- OBD DATABASE ----------------------

OBD = {
    "P0100": {
        "name": "Mass Air Flow Circuit",
        "causes": ["MAF sensor fault", "Damaged wiring",
                   "Poor connector", "Air intake problem"],
        "tests": ["Inspect MAF connector and wiring",
                  "Check power and ground using OEM wiring data",
                  "Inspect air intake pipes",
                  "Compare live airflow with manufacturer specifications"]
    },
    "P0101": {
        "name": "Mass Air Flow Range/Performance",
        "causes": ["Dirty MAF", "Air leak", "Blocked air filter",
                   "Incorrect airflow measurement"],
        "tests": ["Inspect air filter",
                  "Inspect intake pipes",
                  "Check for unmetered air",
                  "Compare MAF readings with OEM data"]
    },
    "P0110": {
        "name": "Intake Air Temperature Sensor",
        "causes": ["IAT sensor failure", "Open circuit",
                   "Short circuit", "Connector damage"],
        "tests": ["Compare cold-soak reading with ambient temperature",
                  "Inspect sensor connector",
                  "Check circuit using the correct wiring diagram"]
    },
    "P0115": {
        "name": "Coolant Temperature Sensor Circuit",
        "causes": ["ECT sensor fault", "Wiring damage",
                   "Poor connection", "Coolant circulation problem"],
        "tests": ["Check coolant level when engine is cold",
                  "Compare cold-soak temperature with ambient",
                  "Inspect sensor wiring",
                  "Check temperature readings while warming up"]
    },
    "P0128": {
        "name": "Coolant Temperature Below Thermostat Regulation",
        "causes": ["Thermostat stuck open",
                   "Coolant temperature sensor error",
                   "Low coolant"],
        "tests": ["Check coolant level when cold",
                  "Monitor warm-up temperature",
                  "Check thermostat operation using OEM procedure"]
    },
    "P0130": {
        "name": "Oxygen Sensor Circuit Bank 1 Sensor 1",
        "causes": ["Oxygen sensor fault", "Wiring damage",
                   "Exhaust leak", "Heater circuit problem"],
        "tests": ["Inspect wiring",
                  "Check exhaust leaks",
                  "Test heater circuit",
                  "Review sensor response using scan data"]
    },
    "P0171": {
        "name": "System Too Lean Bank 1",
        "causes": ["Vacuum leak", "Low fuel pressure",
                   "MAF sensor error", "Injector restriction",
                   "PCV leak"],
        "tests": ["Inspect vacuum and PCV hoses",
                  "Check fuel trims",
                  "Smoke-test intake system",
                  "Check fuel pressure to OEM specifications",
                  "Inspect MAF readings"]
    },
    "P0172": {
        "name": "System Too Rich Bank 1",
        "causes": ["Leaking injector", "Excess fuel pressure",
                   "MAF error", "Purge valve fault"],
        "tests": ["Review fuel trims",
                  "Check fuel pressure",
                  "Inspect purge valve",
                  "Check injector leakage"]
    },
    "P0201": {
        "name": "Injector Circuit Cylinder 1",
        "causes": ["Injector fault", "Connector damage",
                   "Wiring fault", "Driver circuit issue"],
        "tests": ["Inspect injector connector",
                  "Check wiring using OEM diagram",
                  "Use approved injector circuit test equipment"]
    },
    "P0300": {
        "name": "Random/Multiple Cylinder Misfire",
        "causes": ["Ignition problem", "Fuel delivery issue",
                   "Vacuum leak", "Compression problem",
                   "Timing problem"],
        "tests": ["Check misfire counters",
                  "Inspect spark plugs and coils",
                  "Check fuel delivery",
                  "Check compression if needed",
                  "Review fuel trims"]
    },
    "P0301": {
        "name": "Cylinder 1 Misfire",
        "causes": ["Spark plug", "Ignition coil",
                   "Injector", "Compression issue"],
        "tests": ["Inspect cylinder 1 spark plug",
                  "Check coil and connector",
                  "Check injector operation",
                  "Perform compression test if required"]
    },
    "P0325": {
        "name": "Knock Sensor Circuit",
        "causes": ["Knock sensor fault", "Damaged wiring",
                   "Connector problem"],
        "tests": ["Inspect sensor wiring",
                  "Check mounting and installation",
                  "Follow OEM electrical test procedure"]
    },
    "P0335": {
        "name": "Crankshaft Position Sensor Circuit",
        "causes": ["Crank sensor fault", "Wiring damage",
                   "Reluctor issue", "Connector problem"],
        "tests": ["Check engine RPM while cranking",
                  "Inspect sensor wiring",
                  "Check signal using suitable test equipment"]
    },
    "P0340": {
        "name": "Camshaft Position Sensor Circuit",
        "causes": ["Cam sensor fault", "Wiring issue",
                   "Timing problem", "Connector fault"],
        "tests": ["Check camshaft sensor connector",
                  "Review cam/crank synchronization data",
                  "Inspect mechanical timing if indicated"]
    },
    "P0401": {
        "name": "EGR Flow Insufficient",
        "causes": ["Blocked EGR passages", "EGR valve fault",
                   "Control circuit problem"],
        "tests": ["Inspect EGR passages",
                  "Test valve operation",
                  "Check feedback and control data"]
    },
    "P0420": {
        "name": "Catalyst Efficiency Below Threshold",
        "causes": ["Catalyst deterioration", "Exhaust leak",
                   "Oxygen sensor problem", "Engine misfire"],
        "tests": ["Resolve misfires first",
                  "Check fuel mixture",
                  "Inspect exhaust leaks",
                  "Review oxygen sensor signals"]
    },
    "P0442": {
        "name": "EVAP Small Leak",
        "causes": ["Fuel cap seal", "EVAP hose leak",
                   "Purge valve", "Vent valve"],
        "tests": ["Inspect fuel cap",
                  "Inspect EVAP hoses",
                  "Perform approved EVAP smoke test"]
    },
    "P0455": {
        "name": "EVAP Large Leak",
        "causes": ["Disconnected hose", "Fuel cap problem",
                   "Vent valve fault", "Tank leak"],
        "tests": ["Inspect EVAP connections",
                  "Inspect fuel cap",
                  "Perform approved smoke test"]
    },
    "P0500": {
        "name": "Vehicle Speed Sensor",
        "causes": ["Speed sensor fault", "Wiring issue",
                   "Tone ring damage"],
        "tests": ["Compare wheel speed readings",
                  "Inspect sensor wiring",
                  "Inspect tone ring"]
    },
    "P0562": {
        "name": "System Voltage Low",
        "causes": ["Weak battery", "Alternator fault",
                   "Poor ground", "Loose battery connection"],
        "tests": ["Test battery condition",
                  "Test charging system under load",
                  "Inspect terminals and grounds"]
    },
    "P0700": {
        "name": "Transmission Control System Request",
        "causes": ["Transmission module fault stored",
                   "Transmission electrical issue",
                   "Transmission control problem"],
        "tests": ["Scan transmission module directly",
                  "Retrieve manufacturer-specific codes",
                  "Review transmission live data"]
    }
}

# ----------------------- SYMPTOMS --------------------------

SYMPTOMS = {
    "Engine will not start": [
        "Check battery condition and cranking speed",
        "Check fuel supply and pressure",
        "Check crankshaft RPM signal while cranking",
        "Check ignition and injection commands using approved tools",
        "Check compression and mechanical timing if necessary"
    ],
    "Rough idle": [
        "Scan all available control modules",
        "Review fuel trims",
        "Inspect vacuum and PCV hoses",
        "Check misfire counters",
        "Check ignition and compression if indicated"
    ],
    "Overheating": [
        "Stop engine if temperature is unsafe",
        "Allow engine to cool completely before checking coolant",
        "Inspect coolant leaks",
        "Check radiator fan operation",
        "Check thermostat and water pump using OEM procedure"
    ],
    "Poor acceleration": [
        "Scan for stored and pending codes",
        "Review throttle and airflow data",
        "Check fuel delivery",
        "Inspect intake and boost leaks",
        "Check transmission faults if applicable"
    ],
    "Excessive fuel consumption": [
        "Review fuel trims",
        "Check coolant temperature readings",
        "Inspect MAF/MAP data",
        "Check oxygen sensor operation",
        "Inspect injectors and purge system"
    ],
    "Battery / charging warning": [
        "Test battery condition",
        "Measure charging performance under load",
        "Check voltage drop on cables",
        "Inspect alternator connections",
        "Scan charging management modules"
    ],
    "Brake warning": [
        "Do not drive if braking performance is impaired",
        "Check brake fluid only using safe procedures",
        "Inspect for visible leaks",
        "Scan ABS module",
        "Inspect brakes using approved procedures"
    ],
    "Transmission slipping": [
        "Scan transmission control module",
        "Review transmission temperature and speed data",
        "Inspect for fluid leaks",
        "Check fluid using manufacturer procedure",
        "Investigate wiring and sensor faults"
    ]
}

# ----------------------- PID REFERENCE ---------------------

PID_GUIDE = {
    "Engine RPM": "Warm idle is often around 600–1000 RPM, but specifications vary.",
    "Coolant Temperature": "Many engines operate around 80–105°C when warm. Verify OEM limits.",
    "Intake Air Temperature": "After cold soak, compare with ambient temperature.",
    "Short Term Fuel Trim": "Large persistent corrections require investigation.",
    "Long Term Fuel Trim": "Persistent correction around ±10% can justify further checks.",
    "MAF": "Interpret according to engine size, load and OEM specifications.",
    "MAP": "Compare key-on engine-off reading with local barometric pressure.",
    "Control Module Voltage": "Low voltage can cause misleading faults.",
    "Throttle Position": "Compare commanded and actual values.",
    "Vehicle Speed": "Compare with wheel-speed sensor readings."
}

# ----------------------- SESSION DATA ----------------------

if "report" not in st.session_state:
    st.session_state.report = None

if "history" not in st.session_state:
    st.session_state.history = []

if "tests" not in st.session_state:
    st.session_state.tests = []

if "workshop" not in st.session_state:
    st.session_state.workshop = []

# ----------------------- VIN CHECK -------------------------

def validate_vin(vin):
    vin = vin.strip().upper()

    if not vin:
        return None, "No VIN supplied."

    if not re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", vin):
        return False, "VIN format invalid. A standard VIN has 17 characters and excludes I, O and Q."

    return True, "VIN format accepted. Full manufacturer decoding is not included."

# ----------------------- REPORT BUILDER --------------------

def create_report(vehicle, symptom, timing, warnings,
                  codes, notes, checks):

    return {
        "application": "GARAM AI MECHANIC",
        "version": VERSION,
        "generated": datetime.now().isoformat(timespec="seconds"),
        "vehicle": vehicle,
        "symptom": symptom,
        "timing": timing,
        "warning_lights": warnings,
        "fault_codes": codes,
        "technician_notes": notes,
        "recommended_checks": checks,
        "disclaimer": (
            "Offline diagnostic decision-support only. "
            "Possible causes are not confirmed faults. "
            "Verify all procedures, specifications, wiring and "
            "repair decisions using manufacturer service information."
        )
    }

# ----------------------- SIDEBAR ----------------------------

st.sidebar.title("🔧 GARAM AI")
st.sidebar.caption("LEVEL 10 OFFLINE WORKSHOP")

make = st.sidebar.selectbox(
    "Vehicle manufacturer",
    ["Unknown", "Toyota", "Ford", "Volkswagen",
     "BMW", "Mercedes-Benz", "Honda", "Hyundai",
     "Kia", "Nissan", "Renault", "Peugeot",
     "Fiat", "Opel", "Audi", "Volvo", "Other"]
)

model = st.sidebar.text_input("Vehicle model")

year = st.sidebar.number_input(
    "Model year",
    min_value=1950,
    max_value=date.today().year + 1,
    value=2018
)

engine = st.sidebar.text_input("Engine / displacement")

fuel = st.sidebar.selectbox(
    "Fuel type",
    ["Unknown", "Petrol", "Diesel", "Hybrid", "Electric", "LPG/CNG"]
)

mileage = st.sidebar.number_input(
    "Mileage (km)",
    min_value=0,
    max_value=2000000,
    value=120000,
    step=1000
)

vin = st.sidebar.text_input("VIN (optional)", max_chars=17)

if vin:
    valid, message = validate_vin(vin)
    if valid:
        st.sidebar.success(message)
    else:
        st.sidebar.warning(message)

# ----------------------- HEADER -----------------------------

st.title("🔧 GARAM AI MECHANIC")
st.subheader("LEVEL 10 — OFFLINE DIAGNOSTIC WORKSHOP")
st.caption("Version 10.0 | Local diagnostic decision-support system")

tabs = st.tabs([
    "Diagnosis",
    "OBD-II Library",
    "Live Data",
    "Guided Tests",
    "Wiring Tests",
    "Service Planner",
    "ECU Support",
    "Reports"
])

# ==========================================================
# TAB 1 — DIAGNOSIS
# ==========================================================

with tabs[0]:

    st.header("Advanced vehicle diagnosis")

    col1, col2 = st.columns(2)

    with col1:
        symptom = st.selectbox(
            "Main vehicle problem",
            [
                "Engine will not start",
                "Rough idle",
                "Overheating",
                "Poor acceleration",
                "Excessive fuel consumption",
                "Battery / charging warning",
                "Brake warning",
                "Transmission slipping",
                "Other"
            ]
        )

        timing = st.selectbox(
            "When does the problem happen?",
            [
                "All the time",
                "Cold start",
                "When warm",
                "At idle",
                "Under acceleration",
                "At cruising speed",
                "Intermittently"
            ]
        )

    with col2:
        warnings = st.multiselect(
            "Warning lights",
            [
                "Check engine",
                "Oil pressure",
                "Coolant temperature",
                "Battery",
                "ABS",
                "Airbag",
                "Transmission",
                "DPF",
                "Glow plug",
                "Other"
            ]
        )

        codes_input = st.text_area(
            "OBD-II fault codes",
            placeholder="Example: P0301, P0171, P0420"
        )

    notes = st.text_area(
        "Technician observations",
        placeholder="Noise, smell, recent repairs, driving conditions..."
    )

    if st.button("RUN LEVEL 10 DIAGNOSIS", type="primary",
                 use_container_width=True):

        codes = sorted(set(
            re.findall(r"[PBCU][0-9A-F]{4}", codes_input.upper())
        ))

        code_results = []

        for code in codes:

            if code in OBD:
                data = OBD[code]

                code_results.append({
                    "code": code,
                    "description": data["name"],
                    "possible_causes": data["causes"],
                    "tests": data["tests"]
                })

            else:
                code_results.append({
                    "code": code,
                    "description": "Not found in built-in code library",
                    "possible_causes": [
                        "Manufacturer-specific or unsupported code"
                    ],
                    "tests": [
                        "Read exact definition using vehicle-specific service data",
                        "Check freeze-frame information",
                        "Scan the relevant control module"
                    ]
                })

        checks = SYMPTOMS.get(
            symptom,
            [
                "Record the exact operating conditions",
                "Scan all available control modules",
                "Inspect power, grounds and connectors",
                "Review relevant live data",
                "Compare measurements with OEM specifications"
            ]
        )

        vehicle = {
            "make": make,
            "model": model,
            "year": int(year),
            "engine": engine,
            "fuel": fuel,
            "mileage_km": int(mileage),
            "VIN": vin or "Not supplied"
        }

        st.session_state.report = create_report(
            vehicle,
            symptom,
            timing,
            warnings,
            code_results,
            notes,
            checks
        )

        st.session_state.history.append({
            "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "vehicle": f"{make} {model}",
            "symptom": symptom,
            "codes": ", ".join(codes) or "None"
        })

    if st.session_state.report:

        report = st.session_state.report

        st.success("Diagnostic report generated.")

        st.write("### Vehicle")
        st.json(report["vehicle"])

        st.write("### Main symptom")
        st.write(report["symptom"])
        st.write("Occurrence:", report["timing"])

        st.write("### Fault code analysis")

        if report["fault_codes"]:

            for item in report["fault_codes"]:

                with st.expander(
                    f"{item['code']} — {item['description']}",
                    expanded=True
                ):

                    st.write("**Possible causes**")

                    for cause in item["possible_causes"]:
                        st.write("- " + cause)

                    st.write("**Recommended tests**")

                    for test in item["tests"]:
                        st.write("- " + test)

        else:
            st.info("No fault codes were entered.")

        st.write("### Guided diagnostic sequence")

        for number, check in enumerate(report["recommended_checks"], 1):
            st.write(f"{number}. {check}")

        st.warning(
            "Do not replace a component based only on a fault code. "
            "Confirm the problem through testing."
        )

# ==========================================================
# TAB 2 — OBD DATABASE
# ==========================================================

with tabs[1]:

    st.header("OBD-II offline fault-code library")

    search = st.text_input(
        "Search code or description",
        placeholder="P0301, misfire, airflow..."
    )

    results = []

    for code, data in OBD.items():

        searchable = (
            code + " " + data["name"] + " " +
            " ".join(data["causes"])
        ).lower()

        if search.lower() in searchable:
            results.append((code, data))

    for code, data in results:

        with st.expander(f"{code} — {data['name']}"):

            st.write("**Possible causes**")

            for cause in data["causes"]:
                st.write("- " + cause)

            st.write("**Diagnostic steps**")

            for test in data["tests"]:
                st.write("- " + test)

    st.caption(
        f"{len(results)} matching codes from the "
        f"{len(OBD)}-code built-in database."
    )

# ==========================================================
# TAB 3 — LIVE DATA CSV ANALYZER
# ==========================================================

with tabs[2]:

    st.header("Live OBD data analysis")

    st.write(
        "Export live sensor data from your diagnostic scanner "
        "as a CSV file and upload it here."
    )

    uploaded = st.file_uploader(
        "Upload live-data CSV",
        type=["csv"]
    )

    if uploaded:

        try:

            df = pd.read_csv(uploaded)

            st.write("### Data preview")
            st.dataframe(df.head(300), use_container_width=True)

            numeric_columns = [
                column for column in df.columns
                if pd.api.types.is_numeric_dtype(df[column])
            ]

            if numeric_columns:

                selected = st.multiselect(
                    "Select sensor readings",
                    numeric_columns,
                    default=numeric_columns[:5]
                )

                summary = {}

                for column in selected:

                    values = pd.to_numeric(
                        df[column],
                        errors="coerce"
                    ).dropna()

                    if len(values):

                        summary[column] = {
                            "minimum": round(float(values.min()), 3),
                            "maximum": round(float(values.max()), 3),
                            "average": round(float(values.mean()), 3),
                            "latest": round(float(values.iloc[-1]), 3)
                        }

                        st.write(
                            f"**{column}** — "
                            f"Min: {values.min():.2f}, "
                            f"Max: {values.max():.2f}, "
                            f"Average: {values.mean():.2f}, "
                            f"Latest: {values.iloc[-1]:.2f}"
                        )

                if selected:

                    chart_column = st.selectbox(
                        "Choose a sensor to plot",
                        selected
                    )

                    st.line_chart(
                        pd.to_numeric(
                            df[chart_column],
                            errors="coerce"
                        ).dropna()
                    )

                if st.button("Attach live-data summary to report"):

                    if st.session_state.report:

                        st.session_state.report[
                            "live_data_summary"
                        ] = summary

                        st.success("Live-data summary attached.")

                    else:
                        st.warning(
                            "Run a diagnosis first to create a report."
                        )

            else:
                st.warning("No numeric columns were detected.")

        except Exception as error:
            st.error(f"Could not read CSV: {error}")

    st.subheader("PID interpretation reference")

    for pid, meaning in PID_GUIDE.items():
        st.write(f"**{pid}:** {meaning}")

# ==========================================================
# TAB 4 — GUIDED DIAGNOSTIC TESTS
# ==========================================================

with tabs[3]:

    st.header("Guided fault-isolation procedures")

    test_type = st.selectbox(
        "Choose a diagnostic procedure",
        [
            "No-start diagnosis",
            "Lean mixture diagnosis",
            "Misfire diagnosis",
            "Overheating diagnosis",
            "Charging system diagnosis",
            "Parasitic battery drain"
        ]
    )

    test_plans = {

        "No-start diagnosis": [
            "Test battery condition and cranking voltage.",
            "Confirm engine cranking speed.",
            "Check whether the scan tool sees engine RPM.",
            "Check fuel delivery using approved equipment.",
            "Check ignition and injection commands safely.",
            "Check compression and mechanical timing if required."
        ],

        "Lean mixture diagnosis": [
            "Record fuel trims at warm idle.",
            "Compare fuel trims at a steady raised RPM.",
            "Inspect vacuum and PCV hoses.",
            "Check for unmetered air with an approved smoke test.",
            "Review MAF/MAP readings.",
            "Check fuel pressure against OEM specifications."
        ],

        "Misfire diagnosis": [
            "Identify affected cylinder using misfire counters.",
            "Inspect spark plug and ignition coil.",
            "Check injector operation.",
            "Inspect intake leaks.",
            "Perform compression or leak-down test if required.",
            "Resolve the root cause before condemning the catalyst."
        ],

        "Overheating diagnosis": [
            "Stop engine if overheating.",
            "Never remove a hot pressurized coolant cap.",
            "Check coolant level when completely cold.",
            "Inspect for leaks.",
            "Check radiator fan operation.",
            "Test thermostat and water pump using OEM procedures."
        ],

        "Charging system diagnosis": [
            "Test battery state of health.",
            "Measure charging system performance under load.",
            "Inspect alternator connections.",
            "Perform positive and ground-side voltage-drop tests.",
            "Inspect belt and tensioner.",
            "Scan charging management modules if fitted."
        ],

        "Parasitic battery drain": [
            "Fully charge and test battery.",
            "Allow vehicle modules to enter sleep mode.",
            "Measure current with suitable equipment.",
            "Never crank the engine with a meter connected in series.",
            "Isolate circuits using an approved method.",
            "Repeat measurement after repair."
        ]
    }

    st.write("### Diagnostic sequence")

    for index, step in enumerate(test_plans[test_type], 1):

        st.checkbox(
            f"{index}. {step}",
            key=f"test_{test_type}_{index}"
        )

    st.caption(
        "These are general diagnostic procedures. "
        "Use manufacturer-specific instructions for exact values and methods."
    )

# ==========================================================
# TAB 5 — WIRING AND COMPONENT WORKSHEET
# ==========================================================

with tabs[4]:

    st.header("Electrical and sensor testing worksheet")

    st.warning(
        "No vehicle-specific wiring diagrams or ECU pinouts are embedded. "
        "Never guess connector pin numbers."
    )

    component = st.selectbox(
        "Component",
        [
            "MAF sensor",
            "MAP sensor",
            "Coolant temperature sensor",
            "Crankshaft position sensor",
            "Camshaft position sensor",
            "Oxygen sensor",
            "Fuel injector",
            "Ignition coil",
            "Wheel speed sensor",
            "Alternator",
            "Other"
        ]
    )

    circuit = st.selectbox(
        "Circuit being tested",
        [
            "Power / reference",
            "Ground",
            "Signal",
            "Heater",
            "CAN communication",
            "Continuity"
        ]
    )

    instrument = st.selectbox(
        "Testing instrument",
        [
            "Digital multimeter",
            "Oscilloscope",
            "Current clamp",
            "Scan tool",
            "Other"
        ]
    )

    expected = st.text_input("Expected value from service manual")
    measured = st.text_input("Measured value")

    result = st.selectbox(
        "Test result",
        ["Not tested", "Pass", "Fail", "Inconclusive"]
    )

    test_notes = st.text_area("Technician test notes")

    if st.button("SAVE TEST RESULT"):

        entry = {
            "component": component,
            "circuit": circuit,
            "instrument": instrument,
            "expected": expected,
            "measured": measured,
            "result": result,
            "notes": test_notes,
            "time": datetime.now().isoformat(timespec="minutes")
        }

        st.session_state.tests.append(entry)

        st.success("Test result saved to this session.")

    if st.session_state.tests:

        st.subheader("Saved test results")

        st.dataframe(
            pd.DataFrame(st.session_state.tests),
            use_container_width=True
        )

# ==========================================================
# TAB 6 — SERVICE PLANNER
# ==========================================================

with tabs[5]:

    st.header("Preventive maintenance planner")

    interval = st.number_input(
        "Service interval (km)",
        min_value=1000,
        max_value=50000,
        value=10000,
        step=1000
    )

    last_service = st.number_input(
        "Mileage at last service",
        min_value=0,
        max_value=2000000,
        value=max(0, int(mileage) - int(interval)),
        step=500
    )

    next_service = last_service + interval
    remaining = next_service - int(mileage)

    col1, col2, col3 = st.columns(3)

    col1.metric("Next service", f"{next_service:,} km")
    col2.metric("Distance remaining", f"{remaining:,} km")
    col3.metric(
        "Status",
        "DUE / OVERDUE" if remaining <= 0 else "UPCOMING"
    )

    st.subheader("Maintenance checklist")

    maintenance = [
        "Engine oil and filter",
        "Air filter",
        "Cabin filter",
        "Brake fluid",
        "Coolant",
        "Brake pads and discs",
        "Tyres and tyre pressure",
        "Drive belts",
        "Battery and charging system",
        "Transmission service",
        "Timing belt/chain schedule",
        "DPF / AdBlue system if fitted"
    ]

    for item in maintenance:
        st.checkbox(item, key="maintenance_" + item)

    st.caption(
        "Always verify maintenance intervals against the exact engine "
        "and manufacturer's service schedule."
    )

# ==========================================================
# TAB 7 — ECU AND WORKSHOP SUPPORT
# ==========================================================

with tabs[6]:

    st.header("ECU diagnostic and workshop support")

    st.info(
        "This offline version supports diagnostic planning and "
        "workshop documentation. It does not flash, unlock, clone "
        "or program ECUs."
    )

    st.subheader("ECU readiness checklist")

    ecu_checklist = [
        "Identify exact ECU/module part number",
        "Record ECU software identification",
        "Save complete pre-repair scan",
        "Test battery and charging system",
        "Obtain correct OEM programming procedure",
        "Use authorized programming files and equipment",
        "Confirm legal authorization and vehicle ownership",
        "Back up configuration where supported",
        "Follow manufacturer recovery instructions",
        "Perform post-programming scan and verification"
    ]

    for item in ecu_checklist:
        st.checkbox(item, key="ecu_" + item)

    st.subheader("Workshop job record")

    job_number = st.text_input("Job / work order number")
    technician = st.text_input("Technician name")
    customer_concern = st.text_area("Customer complaint")
    repairs = st.text_area("Repair work performed")
    verification = st.text_area("Post-repair verification")

    if st.button("SAVE WORKSHOP RECORD"):

        st.session_state.workshop.append({
            "job_number": job_number,
            "technician": technician,
            "customer_concern": customer_concern,
            "repairs": repairs,
            "verification": verification,
            "date": datetime.now().isoformat(timespec="minutes")
        })

        st.success("Workshop record saved to this session.")

    if st.session_state.workshop:

        st.dataframe(
            pd.DataFrame(st.session_state.workshop),
            use_container_width=True
        )

# ==========================================================
# TAB 8 — REPORTS AND HISTORY
# ==========================================================

with tabs[7]:

    st.header("Diagnostic reports and workshop history")

    if st.session_state.report:

        report = st.session_state.report

        json_report = json.dumps(
            report,
            indent=4,
            ensure_ascii=False
        )

        st.download_button(
            "DOWNLOAD JSON DIAGNOSTIC REPORT",
            json_report,
            file_name="garam_diagnostic_report.json",
            mime="application/json"
        )

        text_report = []

        text_report.append("GARAM AI MECHANIC")
        text_report.append("LEVEL 10 DIAGNOSTIC REPORT")
        text_report.append("=" * 45)

        text_report.append(
            f"Generated: {report['generated']}"
        )

        text_report.append(
            f"Vehicle: {report['vehicle']}"
        )

        text_report.append(
            f"Symptom: {report['symptom']}"
        )

        text_report.append(
            f"Timing: {report['timing']}"
        )

        text_report.append(
            f"Warning lights: {report['warning_lights']}"
        )

        text_report.append("")
        text_report.append("FAULT CODE ANALYSIS")
        text_report.append("-" * 45)

        for item in report["fault_codes"]:

            text_report.append(
                f"{item['code']} — {item['description']}"
            )

            text_report.append(
                f"Possible causes: {item['possible_causes']}"
            )

            text_report.append(
                f"Recommended tests: {item['tests']}"
            )

            text_report.append("")

        text_report.append("RECOMMENDED CHECKS")

        for check in report["recommended_checks"]:
            text_report.append("- " + check)

        text_report.append("")
        text_report.append("TECHNICIAN NOTES")
        text_report.append(report["technician_notes"])

        text_report.append("")
        text_report.append(report["disclaimer"])

        st.download_button(
            "DOWNLOAD READABLE TXT REPORT",
            "\n".join(text_report),
            file_name="garam_diagnostic_report.txt",
            mime="text/plain"
        )

    else:

        st.info("Run a diagnosis to generate a report.")

    st.subheader("Diagnosis history")

    if st.session_state.history:

        st.dataframe(
            pd.DataFrame(st.session_state.history),
            use_container_width=True
        )

    else:

        st.caption("No diagnostic history in this session.")

    st.subheader("Export saved electrical tests")

    if st.session_state.tests:

        test_csv = pd.DataFrame(
            st.session_state.tests
        ).to_csv(index=False)

        st.download_button(
            "DOWNLOAD TEST WORKSHEET CSV",
            test_csv,
            file_name="garam_electrical_tests.csv",
            mime="text/csv"
        )

    st.subheader("Export workshop records")

    if st.session_state.workshop:

        workshop_csv = pd.DataFrame(
            st.session_state.workshop
        ).to_csv(index=False)

        st.download_button(
            "DOWNLOAD WORKSHOP RECORDS",
            workshop_csv,
            file_name="garam_workshop_records.csv",
            mime="text/csv"
        )

    if st.button("CLEAR SESSION DATA"):

        for key in [
            "report",
            "history",
            "tests",
            "workshop"
        ]:

            st.session_state.pop(key, None)

        st.rerun()

# ----------------------- FOOTER ----------------------------

st.divider()

st.caption(
    "GARAM AI MECHANIC L10 — Offline diagnostic decision-support. "
    "It does not replace professional technicians, OEM service data, "
    "approved diagnostic equipment or safety procedures."
)
