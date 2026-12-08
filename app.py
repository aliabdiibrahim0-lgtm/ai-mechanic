from flask import Flask, render_template_string, request
import os
app = Flask(__name__)
app.secret_key = "ai-mechanic-2026"

OBD2 = {
    "P0300": "Mancata accensione / Random Misfire - Check spark plugs and coils",
    "P0171": "Miscela magra / Too Lean - Check air leak, MAF sensor",
    "P0420": "Catalizzatore bassa efficienza / Catalyst Low - Check converter, O2 sensors",
    "P0401": "EGR insufficiente / EGR Low - Clean EGR valve",
    "P0118": "Temp liquido alta / Coolant Temp High - Check coolant, sensor",
    "P0562": "Batteria bassa / Low Voltage - Check battery, alternator",
}

def ai_diagnose(text):
    t = text.lower()
    if "freno" in t or "brake" in t:
        return "Probabile: Pastiglie freni usurate / Worn brake pads. Controlla spessore pastiglie e dischi. Se rumore metallico, fermati subito."
    if "non parte" in t or "not start" in t or "won't start" in t:
        return "Controlla: 1) Batteria 2) Motorino avviamento 3) Pompa benzina. Prova con cavi / Jump start."
    if "surriscald" in t or "overheat" in t or "temperatura" in t:
        return "Controlla liquido refrigerante, termostato, ventola. NON aprire tappo a caldo. Fermati."
    if "olio" in t or "oil" in t:
        return "Controlla livello olio e perdite. Se spia olio accesa, spegni motore subito."
    return "Descrivi meglio: Quando succede? Rumore? Spia? Controlla livelli olio e acqua. / Describe more: When? Noise? Light? Check oil and coolant."

HTML = """
<!DOCTYPE html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>
<title>AI Mechanic Assistant</title>
<style>body{font-family:Arial;background:#0f172a;color:white;padding:20px;max-width:800px;margin:auto}
.card{background:#1e293b;padding:20px;border-radius:12px;margin:15px 0}
input,textarea,select{width:100%;padding:12px;margin:8px 0;border-radius:8px;border:none}
button{background:#f97316;color:white;padding:12px 20px;border:none;border-radius:8px;font-weight:bold;width:100%;cursor:pointer}
.result{background:#0ea5e9;padding:15px;border-radius:8px;margin-top:10px}</style></head><body>
<h1>🔧 AI Mechanic Assistant</h1><p>Italian + English | OBD2 + AI Diagnosis</p>
<div class='card'><h2>🤖 AI Mechanic</h2>
<form method='post' action='/diagnose'><textarea name='problem' placeholder='Es: La macchina fa rumore quando freno / My car makes noise when braking' required></textarea>
<button type='submit'>Diagnose / Diagnosi</button></form>
{% if diagnosis %}<div class='result'>{{ diagnosis }}</div>{% endif %}</div>
<div class='card'><h2>🔍 OBD2 Code</h2>
<form method='post' action='/obd2'><input name='code' placeholder='Es: P0300' required><button type='submit'>Check Code</button></form>
{% if obd %}<div class='result'>{{ obd }}</div>{% endif %}</div>
<div class='card'><h2>🚗 Garage Version</h2><p>Coming soon: Customer records + Repair history</p></div>
<p style='text-align:center;font-size:12px'>AI Mechanic v1.0 - For real garages</p></body></html>
"""

@app.route("/", methods=["GET"])
def home():
    return render_template_string(HTML, diagnosis=None, obd=None)
@app.route("/diagnose", methods=["POST"])
def diagnose():
    problem = request.form.get("problem","")
    return render_template_string(HTML, diagnosis=ai_diagnose(problem), obd=None)
@app.route("/obd2", methods=["POST"])
def obd2():
    code = request.form.get("code","").upper().strip()
    info = OBD2.get(code, f"{code} not in demo. Try P0300, P0171, P0420")
    return render_template_string(HTML, diagnosis=None, obd=info)
@app.route("/health")
def health():
    return "OK"
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
