import streamlit as st

st.set_page_config(page_title="GARAM AI MECHANIC", page_icon="🔧", layout="wide")

# --- STYLE ---
st.markdown("""
<style>
.main {background-color:#0f0f0f; color:white;}
h1,h2,h3 {color:#FFD700 !important;}
.stButton>button {background:#FFD700; color:black; font-weight:bold; border-radius:12px; height:50px; width:100%;}
.card {background:#1a1a1a; padding:20px; border-radius:15px; border:1px solid #333; margin:10px 0;}
</style>
""", unsafe_allow_html=True)

st.title("🔧 GARAM AI MECHANIC")
st.markdown("### GARAM Luxury Diagnostics. For Every Car.")
st.markdown("**Enter VIN -> Get Your Car -> Get FULL Diagnosis**")

# --- CAR DATA ---
CARS = {
    "BMW": {"Models": {"320d": ["2.0 Diesel 190hp", "2.0 Diesel 150hp"], "X3": ["2.0 Diesel 190hp", "3.0 Diesel 265hp"], "X5": ["3.0 Diesel 265hp", "4.4 Petrol 530hp"]}},
    "Audi": {"Models": {"A4": ["2.0 TDI 150hp", "2.0 TFSI 190hp"], "Q5": ["2.0 TDI 190hp", "3.0 TDI 286hp"], "A3": ["1.6 TDI 116hp", "2.0 TDI 150hp"]}},
    "Mercedes": {"Models": {"C220": ["2.0 Diesel 194hp"], "GLC": ["2.0 Diesel 194hp", "2.0 Petrol 204hp"], "A180": ["1.3 Petrol 136hp"]}},
    "Volkswagen": {"Models": {"Golf": ["1.6 TDI 115hp", "2.0 TDI 150hp", "1.5 TSI 150hp"], "Tiguan": ["2.0 TDI 150hp", "1.5 TSI 150hp"], "Passat": ["2.0 TDI 150hp"]}},
    "Fiat": {"Models": {"Panda": ["1.2 Petrol 69hp", "0.9 TwinAir 85hp"], "500": ["1.2 Petrol 69hp", "0.9 TwinAir 85hp"], "Tipo": ["1.6 Diesel 120hp", "1.4 Petrol 95hp"]}},
    "Toyota": {"Models": {"Yaris": ["1.5 Hybrid 116hp"], "Corolla": ["1.8 Hybrid 140hp", "2.0 Hybrid 196hp"], "RAV4": ["2.5 Hybrid 218hp"]}},
    "Porsche": {"Models": {"911": ["3.0 Petrol 385hp"], "Cayenne": ["3.0 Petrol 353hp"], "Macan": ["2.0 Petrol 265hp"]}},
}

# VIN YEAR CODE
YEAR_CODES = {"A":2010,"B":2011,"C":2012,"D":2013,"E":2014,"F":2015,"G":2016,"H":2017,"J":2018,"K":2019,"L":2020,"M":2021,"N":2022,"P":2023,"R":2024,"S":2025,"T":2026}
WMI = {"WBA":"BMW - Germany","WBY":"BMW - Germany","WAU":"Audi - Germany","WVW":"Volkswagen - Germany","VF1":"Renault - France","ZFA":"Fiat - Italy","ZFF":"Ferrari - Italy","JT":"Toyota - Japan","WP0":"Porsche - Germany","WDD":"Mercedes - Germany","WDC":"Mercedes - Germany"}

def decode_vin(vin):
    vin = vin.strip().upper()
    if len(vin) != 17:
        return None, "VIN must be 17 characters. Example: WBA3A5C50EF123456"
    year_char = vin[9]
    year = YEAR_CODES.get(year_char, "Unknown - Check 10th letter")
    maker = "Unknown"
    for k,v in WMI.items():
        if vin.startswith(k):
            maker = v
            break
    plant = vin[10]
    serial = vin[11:]
    return {"maker":maker, "year":year, "plant":plant, "serial":serial}, None

# --- VIN INPUT ---
st.markdown("### 1. Enter VIN Number (17 letters/numbers)")
vin_input = st.text_input("VIN - Look on windshield or door:", placeholder="Example: WBA3A5C50EF123456", max_chars=17)
if vin_input:
    info, err = decode_vin(vin_input)
    if err:
        st.error(err)
    else:
        st.success(f"✅ VIN Decoded: {info['maker']} | Year: {info['year']} | Plant Code: {info['plant']} | Serial: {info['serial']}")

st.markdown("### 2. Select Your Car")
col1, col2, col3 = st.columns(3)
with col1:
    brand = st.selectbox("Brand", list(CARS.keys()))
with col2:
    model = st.selectbox("Model", list(CARS[brand]["Models"].keys()))
with col3:
    engine = st.selectbox("Engine / kW", CARS[brand]["Models"][model])

st.markdown("### 3. Select Problem")
problem = st.selectbox("What is the problem?", ["Battery / Won't Start","Brake / Brake Oil / Temperature","Engine Overheating","Check Engine Light","Oil Leak","Noise / Vibration","Air Conditioning","Gearbox / Transmission"])

if st.button("🔍 DIAGNOSE NOW - FULL REPORT"):
    st.markdown("---")
    st.markdown(f"## 🚗 {brand} {model} - {engine}")
    if vin_input:
        info,_ = decode_vin(vin_input)
        if info:
            st.markdown(f"**VIN:** {vin_input.upper()} | **Maker:** {info['maker']} | **Year:** {info['year']}")
    st.markdown(f"**Problem:** {problem}")

    # FULL DIAGNOSIS DATABASE
    DIAG = {
        "Battery / Won't Start": ("85% Battery or Alternator", "1. Check battery voltage - Must be 12.6V off, 14.2V running. If below 12V, battery is dead.\n2. Check terminals - Clean rust, tighten.\n3. Check alternator - If voltage drops when running, alternator is faulty.\n4. Check starter - Click sound = starter motor.\n5. Check for parasitic drain - Something draining battery at night.", "Battery: 120-250€ | Alternator: 400-700€ | Starter: 300-500€", "Do NOT jump start many times, it can burn ECU. If car is diesel, check glow plugs in winter."),
        "Brake / Brake Oil / Temperature": ("80% Brake Pads or Brake Fluid", "1. Check brake fluid level - If low, there is a leak. DOT4 only.\n2. Check pads - If less than 3mm, change immediately.\n3. Check discs - If hot / blue / warped, they are overheating.\n4. Check brake temperature - After 10 min driving, discs should not be smoking.\n5. Check ABS sensor - If ABS light on, clean sensor.", "Pads: 80-150€ | Discs + Pads: 200-350€ | Brake Fluid Change: 60-90€", "Do NOT drive if brake pedal goes to floor. Stop car, call mechanic. Brake oil is life."),
        "Engine Overheating": ("75% Thermostat or Water Pump", "1. Check coolant level - Never open when hot!\n2. Check thermostat - If top hose hot, bottom cold, thermostat stuck.\n3. Check fan - Fan must turn on at 95-100C.\n4. Check water pump - Leak under engine = pump.\n5. Check head gasket - White smoke = serious.", "Thermostat: 150-250€ | Water Pump: 300-500€ | Head Gasket: 1000€+", "STOP engine if temp goes to RED. Wait 30 min. Driving hot will destroy engine."),
        "Check Engine Light": ("70% Sensor or Ignition", "1. Read fault code with OBD - P0300 = Misfire, P0171 = Lean, P0420 = Catalyst.\n2. Check spark plugs / coils - Most common.\n3. Check O2 sensor / MAF sensor - Clean MAF with spray.\n4. Check fuel cap - Loose cap causes light.", "OBD Scan: 30-50€ | Spark Plugs: 80-150€ | Sensor: 150-300€", "If light is flashing, STOP. Engine is misfiring and can damage catalyst."),
        "Oil Leak": ("80% Gasket or Seal", "1. Check where oil drops - Front = crank seal, Top = valve cover, Bottom = oil pan.\n2. Check oil level - Never drive low.\n3. Check PCV valve - Blocked PCV causes pressure and leak.", "Gasket: 150-300€ | Seal: 200-400€", "Clean engine, drive 20km, then look again to find exact leak."),
        "Noise / Vibration": ("60% Wheel Bearing or Engine Mount", "1. Noise when turning = CV joint / bearing.\n2. Vibration at 80-100km/h = Wheel balancing.\n3. Vibration at idle = Engine mount.", "Balancing: 30-50€ | Bearing: 150-250€ | Mount: 200-350€", "Check tyre pressure first - Free fix!"),
        "Air Conditioning": ("85% Low Gas or Compressor", "1. Check AC gas pressure - Must be refilled every 2-3 years.\n2. Check compressor clutch - Click when AC on?\n3. Check cabin filter - Dirty filter = weak air.", "Gas Refill: 80-120€ | Compressor: 600-900€ | Filter: 25€", "Run AC 10 min every week even in winter to keep seals alive."),
        "Gearbox / Transmission": ("70% Oil or Clutch / Mechatronic", "1. Check gearbox oil - Dark / burnt smell = change.\n2. Automatic: Jerking = Mechatronic / Solenoid.\n3. Manual: Hard to shift = Clutch / Cable.", "Oil Change: 150-250€ | Clutch: 600-900€ | Mechatronic: 1200€+", "Never tow automatic car in Neutral for long distance."),
    }
    prob, steps, cost, warn = DIAG[problem]
    st.markdown(f"### 🎯 Probability: {prob}")
    st.markdown(f"**FULL STEPS:**\n{steps}")
    st.markdown(f"**💰 ESTIMATED COST:** {cost}")
    st.warning(f"⚠️ WARNING: {warn}")
    st.markdown("---")
    st.markdown("**GARAM AI MECHANIC - Made by Ali | IPSIA Mechanic | Osimo, Italy**")
    st.markdown("For real workshop check, show this report to your mechanic.")

st.markdown("---")
st.caption("GARAM AI - VIN Decoder + Full Diagnosis | v2.0")
