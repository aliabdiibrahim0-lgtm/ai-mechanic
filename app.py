import streamlit as st

st.set_page_config(page_title="GARAM AI MECHANIC", page_icon="🔧", layout="wide")
st.title("GARAM AI MECHANIC")
st.markdown("### GARAM Luxury Diagnostics. For Every Car.")
st.markdown("VIN + Car Type + Full Pain Diagnosis + Service Guide")

# ---------- CAR DATABASE - 12 BRANDS ----------
CARS = {
    "BMW": {"320d": ["2.0 Diesel 190hp", "2.0 Diesel 150hp"], "X3": ["2.0 Diesel 190hp", "3.0 Diesel 265hp"], "X5": ["3.0 Diesel 265hp"], "118i": ["1.5 Petrol 136hp"]},
    "Audi": {"A4": ["2.0 TDI 150hp", "2.0 TFSI 190hp"], "Q5": ["2.0 TDI 190hp"], "A3": ["1.6 TDI 116hp", "2.0 TDI 150hp"], "Q3": ["1.5 TFSI 150hp"]},
    "Mercedes": {"C220": ["2.0 Diesel 194hp"], "GLC": ["2.0 Diesel 194hp"], "A180": ["1.3 Petrol 136hp"], "E200": ["2.0 Petrol 204hp"]},
    "Volkswagen": {"Golf": ["1.6 TDI 115hp", "2.0 TDI 150hp", "1.5 TSI 150hp"], "Tiguan": ["2.0 TDI 150hp"], "Passat": ["2.0 TDI 150hp"], "Polo": ["1.0 TSI 95hp"]},
    "Fiat": {"Panda": ["1.2 Petrol 69hp", "0.9 TwinAir 85hp"], "500": ["1.2 Petrol 69hp"], "Tipo": ["1.6 Diesel 120hp", "1.4 Petrol 95hp"], "500X": ["1.4 Petrol 140hp"]},
    "Toyota": {"Yaris": ["1.5 Hybrid 116hp"], "Corolla": ["1.8 Hybrid 140hp", "2.0 Hybrid 196hp"], "RAV4": ["2.5 Hybrid 218hp"], "C-HR": ["1.8 Hybrid 140hp"]},
    "Porsche": {"911": ["3.0 Petrol 385hp"], "Cayenne": ["3.0 Petrol 353hp"], "Macan": ["2.0 Petrol 265hp"]},
    "Peugeot": {"208": ["1.2 Petrol 100hp"], "3008": ["1.5 Diesel 130hp", "1.2 Petrol 130hp"], "308": ["1.5 Diesel 130hp"], "2008": ["1.2 Petrol 130hp"]},
    "Renault": {"Clio": ["1.0 Petrol 90hp", "1.5 Diesel 95hp"], "Captur": ["1.0 Petrol 90hp"], "Megane": ["1.5 Diesel 115hp"], "Kadjar": ["1.5 Diesel 115hp"]},
    "Ford": {"Fiesta": ["1.0 EcoBoost 100hp"], "Focus": ["1.5 Diesel 120hp", "1.0 EcoBoost 125hp"], "Kuga": ["2.0 Diesel 150hp"], "Puma": ["1.0 EcoBoost 125hp"]},
    "Hyundai": {"i20": ["1.2 Petrol 84hp"], "Tucson": ["1.6 Diesel 136hp", "1.6 Hybrid 230hp"], "i30": ["1.5 Petrol 160hp"], "Kona": ["1.0 Petrol 120hp"]},
    "Kia": {"Picanto": ["1.2 Petrol 84hp"], "Ceed": ["1.6 Diesel 136hp"], "Sportage": ["1.6 Hybrid 230hp"], "Stonic": ["1.0 Petrol 120hp"]},
}

CAR_TYPE = {
    "320d": "Sedan - Family Car", "X3": "SUV - 4x4", "X5": "Big SUV - Luxury", "118i": "Hatchback",
    "A4": "Sedan", "Q5": "SUV - 4x4", "A3": "Hatchback", "Q3": "Small SUV",
    "C220": "Sedan", "GLC": "SUV", "A180": "Hatchback", "E200": "Luxury Sedan",
    "Golf": "Hatchback", "Tiguan": "SUV", "Passat": "Station Wagon / Sedan", "Polo": "Small Hatchback",
    "Panda": "Small City Car", "500": "Small City Car", "Tipo": "Sedan / Hatchback", "500X": "Small SUV",
    "Yaris": "Small Hybrid Hatchback", "Corolla": "Hybrid Sedan / Wagon", "RAV4": "Hybrid SUV 4x4", "C-HR": "Hybrid SUV",
    "911": "Sport Car", "Cayenne": "Luxury SUV", "Macan": "Sport SUV",
    "208": "Small Hatchback", "3008": "SUV", "308": "Hatchback", "2008": "Small SUV",
    "Clio": "Small Hatchback", "Captur": "Small SUV", "Megane": "Hatchback", "Kadjar": "SUV",
    "Fiesta": "Small Hatchback", "Focus": "Hatchback / Wagon", "Kuga": "SUV", "Puma": "Small SUV",
    "i20": "Small Hatchback", "Tucson": "SUV", "i30": "Hatchback", "Kona": "Small SUV",
    "Picanto": "Small City Car", "Ceed": "Hatchback / Wagon", "Sportage": "SUV", "Stonic": "Small SUV",
}

YEAR_CODES = {"A": 2010, "B": 2011, "C": 2012, "D": 2013, "E": 2014, "F": 2015, "G": 2016, "H": 2017, "J": 2018, "K": 2019, "L": 2020, "M": 2021, "N": 2022, "P": 2023, "R": 2024, "S": 2025, "T": 2026}
WMI = {"WBA": "BMW - Germany", "WAU": "Audi - Germany", "WVW": "Volkswagen - Germany", "ZFA": "Fiat - Italy", "JT": "Toyota - Japan", "WP0": "Porsche - Germany", "WDD": "Mercedes - Germany", "WDC": "Mercedes - Germany", "VF1": "Renault - France", "VF3": "Peugeot - France", "WF0": "Ford - Germany / USA", "KMH": "Hyundai - Korea", "KN": "Kia - Korea"}

# ---------- DIAGNOSIS DATABASE - 15 PROBLEMS ----------
# Format: problem -> [probability, why, steps, tools, parts_service, time_cost, warning]
DIAG = {
    "Battery / Won't Start": ["85% Battery or Alternator", "Battery is old, alternator not charging, or something drains battery at night. Cold in Italy winter makes it worse.", "1. Check voltage: 12.6V off, 14.2V running. 2. Clean terminals. 3. Check alternator belt. 4. Check starter click. 5. Check lights left on. 6. Test with another battery. 7. Check parasitic drain with multimeter.", "Multimeter, Wrench 10mm, Wire brush", "Battery + Terminal cleaner + Check alternator belt. Service: Replace battery every 4-5 years.", "Time: 30 min | Cost: Battery 120-250 EUR | Alternator 400-700 EUR", "Do NOT jump many times, can burn ECU."],
    "Brake / Brake Oil / Temperature": ["80% Pads or Brake Fluid", "Pads are worn, fluid is low or old, discs overheated from downhill or heavy load.", "1. Check fluid level DOT4. 2. Check pads thickness min 3mm. 3. Check discs for blue / warped. 4. Check brake hoses for leak. 5. Check ABS sensor. 6. Test brake pedal feel. 7. Bleed brakes if pedal soft.", "Jack, Wrench, Brake fluid DOT4, Bleeder", "Pads + Discs + Fluid. Service: Change fluid every 2 years, check pads every 15000 km.", "Time: 1-2 hours | Cost: Pads 80-150 EUR | Discs+Pads 200-350 EUR | Fluid 60-90 EUR", "Do NOT drive if pedal goes to floor. STOP."],
    "Engine Overheating": ["75% Thermostat or Water Pump", "Coolant low, thermostat stuck closed, fan not working, water pump leak.", "1. Check coolant level cold only. 2. Check top hose hot bottom cold = thermostat. 3. Check fan at 95C. 4. Check pump leak. 5. Check radiator blocked. 6. Check oil in coolant. 7. Check head gasket white smoke.", "Gloves, Coolant, Torch", "Thermostat + Water pump + Coolant. Service: Change coolant every 4 years, check fan.", "Time: 2-3 hours | Cost: Thermostat 150-250 EUR | Pump 300-500 EUR", "STOP if RED. Wait 30 min. Never open hot cap."],
    "Check Engine Light": ["70% Sensor or Ignition", "Spark plug, coil, O2 sensor, MAF sensor, or loose fuel cap.", "1. Read OBD code. 2. Check plugs/coils. 3. Clean MAF. 4. Check O2 sensor. 5. Check fuel cap. 6. Check air filter. 7. Clear code and test drive.", "OBD Scanner, Spark plug wrench", "Plugs + Coils + Sensor. Service: Change plugs every 30000 km, air filter every 20000 km.", "Time: 1 hour | Cost: Scan 30-50 EUR | Plugs 80-150 EUR | Sensor 150-300 EUR", "If light flashing, STOP. Misfire damages catalyst."],
    "Oil Leak": ["80% Gasket or Seal", "Valve cover gasket old, crank seal worn, oil pan damaged, PCV blocked.", "1. Find leak location. 2. Check oil level. 3. Check PCV. 4. Clean engine. 5. Drive 20km. 6. Look again. 7. Tighten bolts to torque.", "Torch, Degreaser, Torque wrench", "Gasket + Seal + New oil. Service: Check oil every 1000 km, change oil every 15000 km.", "Time: 2-4 hours | Cost: Gasket 150-300 EUR | Seal 200-400 EUR", "Never drive with low oil. Engine will seize."],
    "Noise / Vibration": ["60% Bearing or Mount", "Wheel bearing worn, tyre unbalanced, engine mount broken.", "1. Noise when turning = bearing. 2. Vibration 80-100 km/h = balancing. 3. Vibration idle = mount. 4. Check tyres pressure. 5. Check CV joint. 6. Check brake discs. 7. Test on lift.", "Jack, Torque wrench", "Bearing + Balancing + Mount. Service: Balance tyres every 10000 km, rotate tyres.", "Time: 1 hour | Cost: Balancing 30-50 EUR | Bearing 150-250 EUR | Mount 200-350 EUR", "Check tyre pressure first - free fix."],
    "Air Conditioning": ["85% Low Gas or Compressor", "Gas leaked, compressor clutch bad, cabin filter dirty, condenser blocked.", "1. Check gas pressure. 2. Check compressor click. 3. Check cabin filter. 4. Check condenser fan. 5. Check for leak with UV. 6. Check AC belt. 7. Test temp at vent must be 5-8C.", "AC Gauge, Thermometer", "Gas + Filter + Compressor. Service: Refill gas every 2-3 years, filter every 15000 km.", "Time: 1 hour | Cost: Gas 80-120 EUR | Compressor 600-900 EUR | Filter 25 EUR", "Run AC 10 min every week even in winter."],
    "Gearbox / Transmission": ["70% Oil or Clutch / Mechatronic", "Oil old, clutch worn, mechatronic solenoid bad for automatic.", "1. Check oil colour dark = change. 2. Automatic jerking = mechatronic. 3. Manual hard shift = clutch. 4. Check for leak. 5. Check mounts. 6. Scan fault codes. 7. Test all gears.", "OBD, Gearbox oil", "Oil + Clutch + Mechatronic. Service: Change gearbox oil every 60000 km automatic.", "Time: 2-5 hours | Cost: Oil 150-250 EUR | Clutch 600-900 EUR | Mechatronic 1200 EUR+", "Never tow automatic in Neutral long distance."],
    "Turbo Problem / No Power": ["75% Turbo or Intercooler Leak", "Turbo hose cracked, wastegate stuck, oil feed blocked, DPF blocked.", "1. Check turbo hoses for leak. 2. Check boost pressure. 3. Check wastegate. 4. Check intercooler. 5. Check oil feed. 6. Check air filter. 7. Scan boost codes.", "Boost gauge, OBD", "Hose + Turbo + Filter. Service: Change oil every 10000 km for turbo cars, idle 30 sec before off.", "Time: 2-3 hours | Cost: Hose 80-150 EUR | Turbo 1200-2000 EUR", "Never turn off turbo engine immediately after highway. Wait 1 min."],
    "DPF / Particulate Filter Blocked": ["80% Short Trips / No Regeneration", "Diesel DPF blocked because car only does short city trips, never highway.", "1. Check DPF light. 2. Drive 30 min at 2500 RPM highway. 3. Check differential pressure sensor. 4. Forced regeneration with diagnostic. 5. Check EGR. 6. Check oil level too high. 7. Check injectors.", "Diagnostic tool", "DPF Cleaning + Sensor. Service: Drive highway 30 min every week if you have diesel.", "Time: 1-2 hours | Cost: Cleaning 200-350 EUR | New DPF 1000-1800 EUR", "If DPF light + Check Engine together, do NOT keep driving slow."],
    "EGR Valve Problem": ["70% Carbon Buildup", "EGR blocked by carbon, car hesitates, black smoke.", "1. Scan EGR codes. 2. Remove and clean EGR. 3. Check vacuum hoses. 4. Check intake carbon. 5. Clean intake. 6. Test drive. 7. Check DPF also.", "Carbon cleaner, Wrenches", "EGR Cleaning + Gasket. Service: Use good diesel, highway drive, clean every 80000 km.", "Time: 2 hours | Cost: Cleaning 150-250 EUR | New EGR 350-600 EUR", "Do NOT delete EGR, illegal in Italy and fails inspection."],
    "Suspension / Shock Absorber": ["75% Shock or Bushing", "Shock leaking, bushing worn, spring broken, car bounces.", "1. Push car down - if bounces 3 times = shock bad. 2. Check shock leak. 3. Check bushings cracks. 4. Check springs. 5. Check wheel alignment. 6. Check top mount noise. 7. Test drive on bumpy road.", "Jack, Spring compressor", "Shocks + Bushings + Alignment. Service: Check suspension every 40000 km.", "Time: 2-3 hours | Cost: Shock pair 250-400 EUR | Bushing 100-200 EUR", "Bad suspension = longer braking distance. Dangerous."],
    "Steering / Power Steering": ["70% Pump or Rack Leak", "Power steering fluid low, pump noisy, rack leaking.", "1. Check fluid level. 2. Check hoses leak. 3. Check pump noise when turning. 4. Check belt. 5. Check rack boots. 6. Check alignment. 7. Check electric steering fault code.", "Power steering fluid", "Fluid + Pump + Rack. Service: Change fluid every 60000 km, check belt.", "Time: 1-3 hours | Cost: Fluid 50 EUR | Pump 300-500 EUR | Rack 600-900 EUR", "If steering becomes very heavy suddenly, STOP safely."],
    "Lights / Electrical": ["80% Bulb, Fuse or Battery", "Bulb burnt, fuse blown, wiring corrosion.", "1. Check bulb. 2. Check fuse box. 3. Check ground wire. 4. Check battery voltage. 5. Check alternator. 6. Check switch. 7. Check wiring for water.", "Multimeter, Fuses", "Bulb + Fuse + Wiring. Service: Check all lights every month.", "Time: 30 min | Cost: Bulb 10-30 EUR | Fuse 5 EUR | Wiring 80-150 EUR", "Driving without lights at night = fine in Italy. Check before trip."],
    "Hybrid Battery / Electric": ["65% Hybrid Battery Cell", "Hybrid battery weak, 12V battery dead, inverter overheating.", "1. Check 12V battery first. 2. Scan hybrid codes. 3. Check battery fan filter. 4. Check cell voltage. 5. Check inverter coolant. 6. Check brake regeneration. 7. Test EV mode.", "Hybrid diagnostic", "12V Battery + Hybrid fan filter. Service: Clean hybrid fan filter every 20000 km, drive regularly.", "Time: 1-2 hours | Cost: 12V Battery 120-200 EUR | Hybrid cell repair 500-1500 EUR", "Never open orange high voltage cables. Only specialist."],
}

# ---------- UI ----------
st.markdown("### 1. Enter VIN Number (17 letters)")
vin_input = st.text_input("VIN - On windshield or door:", placeholder="Example: WBA3A5C50EF123456", max_chars=17)
if vin_input:
    vin = vin_input.strip().upper()
    if len(vin) != 17:
        st.error("VIN must be 17 characters")
    else:
        year = YEAR_CODES.get(vin[9], "Unknown")
        maker = "Unknown"
        for k, v in WMI.items():
            if vin.startswith(k):
                maker = v
                break
        st.success(f"VIN Decoded: {maker} | Year: {year} | Plant Code: {vin[10]} | Serial: {vin[11:]}")

st.markdown("### 2. Select Your Car")
c1, c2, c3 = st.columns(3)
with c1:
    brand = st.selectbox("Brand", list(CARS.keys()))
with c2:
    model = st.selectbox("Model", list(CARS[brand].keys()))
with c3:
    engine = st.selectbox("Engine", CARS[brand][model])

car_type = CAR_TYPE.get(model, "Car")
st.info(f"Your Car: {brand} {model} | Type: {car_type} | Engine: {engine}")

st.markdown("### 3. What is the PAIN? Select Problem")
problem = st.selectbox("Pain / Problem:", list(DIAG.keys()))

if st.button("DIAGNOSE NOW - FULL REPORT"):
    st.markdown("---")
    st.markdown(f"## {brand} {model} - {engine}")
    st.markdown(f"**Type:** {car_type}")
    if vin_input:
        st.markdown(f"**VIN:** {vin_input.upper()}")
    st.markdown(f"**Pain:** {problem}")
    prob, why, steps, tools, parts, timecost, warn = DIAG[problem]
    st.markdown(f"### Probability: {prob}")
    st.markdown(f"**WHY THIS HAPPENS:** {why}")
    st.markdown(f"**FULL STEPS TO FIX:**")
    st.markdown(steps)
    st.markdown(f"**TOOLS YOU NEED:** {tools}")
    st.markdown(f"**PARTS + SERVICE:** {parts}")
    st.markdown(f"**TIME + COST:** {timecost}")
    st.warning(f"WARNING: {warn}")
    st.markdown("---")
    st.markdown("### SERVICE REMINDER FOR THIS CAR")
    if "Diesel" in engine:
        st.markdown("Oil change every 15000 km | Diesel: Highway drive 30 min weekly for DPF | Check glow plugs in winter")
    elif "Hybrid" in engine:
        st.markdown("Oil change every 15000 km | Clean hybrid fan filter every 20000 km | Check 12V battery every year")
    elif "Petrol" in engine:
        st.markdown("Oil change every 15000 km | Spark plugs every 30000 km | Air filter every 20000 km")
    else:
        st.markdown("Oil change every 15000 km | Check brakes every 15000 km | Check tyres every month")
    st.markdown("**GARAM AI MECHANIC - Made by Ali | IPSIA Mechanic | Osimo, Italy**")

st.markdown("---")
st.caption("GARAM AI - VIN + Car Type + Full Pain Diagnosis + Service | v3.0 COMPLETE")
