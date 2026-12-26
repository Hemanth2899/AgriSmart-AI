"""Crop knowledge base. Durations/stages are TYPICAL values and scale with the variety duration the farmer enters.
Fertilizer entries give timing + nutrient focus ONLY. No kg/acre doses are generated here: doses must come from
a soil test and PJTSAU / ANGRAU / ICAR recommendations for the variety (see data_sources in README)."""
from datetime import date, timedelta

DOSE_EN = "Dose: follow soil-test report and PJTSAU/ANGRAU recommendation for your variety. Ask your Mandal Agriculture Officer / Rythu Bharosa Kendra."
DOSE_TE = "మోతాదు: మీ భూసార పరీక్ష మరియు మీ రకానికి PJTSAU/ANGRAU సిఫారసు ప్రకారం వేయండి. మండల వ్యవసాయ అధికారి / రైతు భరోసా కేంద్రాన్ని సంప్రదించండి."

# stages: (key, from_fraction, to_fraction, en, te)
# tasks : (fraction_of_duration, type, en, te, [fertilizer products])
CROPS = {
 "paddy": dict(en="Paddy (Rice)", te="వరి", duration=120, seasons=["kharif", "rabi"], water="assured", soils=["loamy", "black", "clay"],
  critical=["tillering", "panicle_initiation", "flowering"], towns=[],
  stages=[("establishment", 0, .15, "Establishment", "నాటు స్థిరపడటం"), ("tillering", .15, .40, "Tillering", "పిలకలు వేయడం"),
          ("panicle_initiation", .40, .60, "Panicle initiation", "కంకి ఏర్పడే దశ"), ("flowering", .60, .75, "Flowering", "పూత దశ"),
          ("grain_filling", .75, .92, "Grain filling", "గింజ గట్టిపడటం"), ("maturity", .92, 1, "Maturity", "కోత దశ")],
  tasks=[(0, "fertilizer", "Basal fertilizer (phosphorus, potash, zinc as soil test advises; part of nitrogen)", "ప్రాథమిక ఎరువు (భూసార పరీక్ష ప్రకారం భాస్వరం, పొటాష్, జింక్; నత్రజనిలో కొంత భాగం)", ["DAP", "MOP", "Zinc sulphate", "Urea"]),
         (.17, "fertilizer", "Nitrogen top-dressing at active tillering", "పిలకల దశలో నత్రజని పైపాటు", ["Urea"]),
         (.42, "fertilizer", "Nitrogen (and potash if advised) at panicle initiation", "కంకి ఏర్పడే దశలో నత్రజని (అవసరమైతే పొటాష్)", ["Urea", "MOP"]),
         (.2, "weed", "Weed control", "కలుపు నివారణ", []), (.4, "weed", "Second weeding", "రెండో కలుపు తీత", []),
         (.2, "irrigation", "Keep shallow water; do not let field dry at tillering", "పిలకల దశలో పొలం ఆరిపోకుండా తేలికగా నీరు ఉంచండి", []),
         (.62, "irrigation", "Maintain water at flowering (critical stage)", "పూత దశలో నీరు ఉంచండి (కీలక దశ)", [])]),
 "cotton": dict(en="Cotton", te="పత్తి", duration=170, seasons=["kharif"], water="limited", soils=["black", "loamy"],
  critical=["flowering_squaring", "boll_development"], towns=["Adilabad", "Warangal", "Guntur", "Nalgonda", "Khammam", "Kurnool"],
  stages=[("seedling", 0, .15, "Seedling", "మొలక దశ"), ("vegetative", .15, .30, "Vegetative growth", "శాఖీయ పెరుగుదల"), ("flowering_squaring", .30, .55, "Squaring & flowering", "మొగ్గ, పూత దశ"),
          ("boll_development", .55, .80, "Boll development", "కాయ అభివృద్ధి"), ("boll_opening", .80, 1, "Boll opening / picking", "కాయ పగిలే / పత్తి తీత దశ")],
  tasks=[(0, "fertilizer", "Basal fertilizer", "ప్రాథమిక ఎరువు", ["DAP", "MOP"]), (.2, "fertilizer", "First nitrogen top-dressing (around squaring)", "మొగ్గ దశలో మొదటి నత్రజని పైపాటు", ["Urea"]),
         (.38, "fertilizer", "Second top-dressing at flowering", "పూత దశలో రెండో పైపాటు", ["Urea", "MOP"]), (.15, "weed", "Weeding / intercultivation", "కలుపు తీత / అంతర కృషి", []),
         (.35, "irrigation", "Irrigate at flowering if no rain", "వర్షం లేకపోతే పూత దశలో నీరు పెట్టండి", []), (.6, "irrigation", "Irrigate at boll development if dry", "కాయ దశలో పొడిగా ఉంటే నీరు పెట్టండి", [])]),
 "maize": dict(en="Maize", te="మొక్కజొన్న", duration=110, seasons=["kharif", "rabi"], water="limited", soils=["red", "loamy", "black"],
  critical=["knee_high", "tasseling_silking"], towns=["Nizamabad", "Karimnagar", "Jagtial", "Khammam"],
  stages=[("seedling", 0, .2, "Seedling", "మొలక దశ"), ("knee_high", .2, .4, "Knee-high / rapid growth", "మోకాలి ఎత్తు / వేగవంతమైన పెరుగుదల"), ("tasseling_silking", .4, .6, "Tasseling & silking", "పుష్పగుచ్ఛ, పట్టు దశ"),
          ("grain_filling", .6, .88, "Grain filling", "గింజ నిండే దశ"), ("maturity", .88, 1, "Maturity", "కోత దశ")],
  tasks=[(0, "fertilizer", "Basal fertilizer", "ప్రాథమిక ఎరువు", ["DAP", "MOP"]), (.25, "fertilizer", "Nitrogen top-dressing at knee-high stage", "మోకాలి ఎత్తు దశలో నత్రజని పైపాటు", ["Urea"]),
         (.45, "fertilizer", "Nitrogen at tasseling", "పుష్పగుచ్ఛ దశలో నత్రజని", ["Urea"]), (.2, "weed", "Weed control", "కలుపు నివారణ", []),
         (.3, "irrigation", "Irrigate at knee-high stage", "మోకాలి ఎత్తు దశలో నీరు", []), (.5, "irrigation", "Irrigate at tasseling/silking (very critical)", "పుష్పగుచ్ఛ/పట్టు దశలో నీరు (అత్యంత కీలకం)", [])]),
 "chilli": dict(en="Chilli", te="మిరప", duration=150, seasons=["kharif", "rabi"], water="limited", soils=["black", "red", "loamy"],
  critical=["flowering", "fruiting"], towns=["Guntur", "Khammam", "Warangal", "Mahabubabad", "Prakasam"],
  stages=[("establishment", 0, .2, "Transplant establishment", "నారు నాటి స్థిరపడటం"), ("vegetative", .2, .4, "Vegetative", "శాఖీయ దశ"), ("flowering", .4, .55, "Flowering", "పూత దశ"),
          ("fruiting", .55, .85, "Fruiting & picking", "కాయ దశ / కోత"), ("final_picking", .85, 1, "Final picking", "చివరి కోతలు")],
  tasks=[(0, "fertilizer", "Basal fertilizer", "ప్రాథమిక ఎరువు", ["DAP", "MOP"]), (.2, "fertilizer", "First top-dressing", "మొదటి పైపాటు", ["Urea"]), (.4, "fertilizer", "Top-dressing at flowering / fruit set", "పూత, కాయ కట్టే దశలో పైపాటు", ["Urea", "MOP"]),
         (.15, "weed", "Weeding", "కలుపు తీత", []), (.45, "irrigation", "Do not let plants stress at flowering/fruit set", "పూత, కాయ కట్టే దశలో మొక్కలు ఎండకుండా నీరు ఇవ్వండి", [])]),
 "groundnut": dict(en="Groundnut", te="వేరుశనగ", duration=110, seasons=["kharif", "rabi", "summer"], water="limited", soils=["red", "sandy", "loamy"],
  critical=["flowering", "pegging", "pod_development"], towns=["Anantapur", "Kurnool", "Wanaparthy", "Nagarkurnool", "Mahabubnagar"],
  stages=[("seedling", 0, .2, "Seedling", "మొలక దశ"), ("flowering", .2, .4, "Flowering", "పూత దశ"), ("pegging", .4, .55, "Pegging", "ఊడలు దిగే దశ"),
          ("pod_development", .55, .85, "Pod development", "కాయ అభివృద్ధి"), ("maturity", .85, 1, "Maturity", "కోత దశ")],
  tasks=[(0, "fertilizer", "Basal fertilizer", "ప్రాథమిక ఎరువు", ["SSP", "DAP"]), (.35, "fertilizer", "Gypsum application at flowering/pegging (calcium & sulphur for pods)", "పూత/ఊడలు దిగే దశలో జిప్సం (కాయలకు కాల్షియం, గంధకం)", ["Gypsum"]),
         (.2, "weed", "Weeding & earthing up", "కలుపు తీత, మట్టి ఎగదోయడం", []), (.3, "irrigation", "Irrigate at flowering if dry", "పొడిగా ఉంటే పూత దశలో నీరు", []), (.5, "irrigation", "Irrigate at pegging/pod development (critical)", "ఊడలు/కాయ దశలో నీరు (కీలకం)", [])]),
 "turmeric": dict(en="Turmeric", te="పసుపు", duration=270, seasons=["kharif"], water="assured", soils=["loamy", "black", "red"],
  critical=["rhizome_development"], towns=["Nizamabad", "Jagtial", "Nirmal", "Kadapa", "Guntur"],
  stages=[("sprouting", 0, .12, "Sprouting", "మొలకెత్తడం"), ("vegetative", .12, .45, "Vegetative growth", "శాఖీయ పెరుగుదల"), ("rhizome_development", .45, .8, "Rhizome development", "కొమ్ము అభివృద్ధి"), ("maturity", .8, 1, "Maturity (leaves dry)", "పక్వ దశ (ఆకులు ఎండటం)")],
  tasks=[(0, "fertilizer", "Basal fertilizer / organic manure", "ప్రాథమిక ఎరువు / సేంద్రియ ఎరువు", ["SSP", "MOP"]), (.17, "fertilizer", "First top-dressing", "మొదటి పైపాటు", ["Urea"]),
         (.33, "fertilizer", "Second top-dressing", "రెండో పైపాటు", ["Urea", "MOP"]), (.45, "fertilizer", "Third top-dressing (potash for rhizome)", "మూడో పైపాటు (కొమ్ముకు పొటాష్)", ["MOP"]),
         (.2, "weed", "Weeding & earthing up", "కలుపు తీత, మట్టి ఎగదోయడం", []), (.5, "irrigation", "Regular moisture during rhizome development", "కొమ్ము అభివృద్ధి దశలో తేమ నిలపండి", [])]),
 "redgram": dict(en="Red gram (Pigeon pea)", te="కంది", duration=160, seasons=["kharif"], water="rainfed", soils=["red", "black", "loamy"],
  critical=["flowering", "pod_filling"], towns=["Vikarabad", "Sangareddy", "Kurnool", "Mahabubnagar"],
  stages=[("seedling", 0, .2, "Seedling", "మొలక దశ"), ("vegetative", .2, .5, "Vegetative", "శాఖీయ దశ"), ("flowering", .5, .7, "Flowering", "పూత దశ"), ("pod_filling", .7, .9, "Pod filling", "కాయ నిండే దశ"), ("maturity", .9, 1, "Maturity", "కోత దశ")],
  tasks=[(0, "fertilizer", "Basal fertilizer (phosphorus)", "ప్రాథమిక ఎరువు (భాస్వరం)", ["DAP", "SSP"]), (.2, "weed", "Weeding", "కలుపు తీత", []), (.55, "irrigation", "If dry spell at flowering/pod filling, give protective irrigation", "పూత/కాయ దశలో వర్షాభావం ఉంటే ప్రాణరక్షక నీరు", [])]),
 "soybean": dict(en="Soybean", te="సోయాచిక్కుడు", duration=100, seasons=["kharif"], water="rainfed", soils=["black", "loamy"],
  critical=["flowering", "pod_filling"], towns=["Adilabad", "Nirmal", "Nizamabad", "Kamareddy"],
  stages=[("seedling", 0, .2, "Seedling", "మొలక దశ"), ("vegetative", .2, .45, "Vegetative", "శాఖీయ దశ"), ("flowering", .45, .65, "Flowering", "పూత దశ"), ("pod_filling", .65, .9, "Pod filling", "కాయ నిండే దశ"), ("maturity", .9, 1, "Maturity", "కోత దశ")],
  tasks=[(0, "fertilizer", "Basal fertilizer", "ప్రాథమిక ఎరువు", ["SSP", "DAP"]), (.2, "weed", "Weeding", "కలుపు తీత", []), (.5, "irrigation", "Protective irrigation at flowering/pod filling if dry", "పొడిగా ఉంటే పూత/కాయ దశలో నీరు", [])]),
 "tomato": dict(en="Tomato", te="టమాటా", duration=120, seasons=["kharif", "rabi", "summer"], water="assured", soils=["loamy", "red"],
  critical=["flowering", "fruiting"], towns=["Chittoor", "Kurnool", "Ranga Reddy"],
  stages=[("establishment", 0, .2, "Transplant establishment", "నారు స్థిరపడటం"), ("vegetative", .2, .4, "Vegetative", "శాఖీయ దశ"), ("flowering", .4, .55, "Flowering", "పూత దశ"), ("fruiting", .55, 1, "Fruiting & picking", "కాయ దశ / కోత")],
  tasks=[(0, "fertilizer", "Basal fertilizer", "ప్రాథమిక ఎరువు", ["DAP", "MOP"]), (.25, "fertilizer", "Top-dressing", "పైపాటు", ["Urea"]), (.45, "fertilizer", "Top-dressing at flowering", "పూత దశలో పైపాటు", ["Urea", "MOP"]),
         (.2, "weed", "Weeding", "కలుపు తీత", []), (.45, "irrigation", "Even moisture at flowering/fruiting", "పూత/కాయ దశలో తేమ సమానంగా ఉంచండి", [])]),
}
COMMON = {"inspection": ("Inspect crop for pests and diseases", "పురుగులు, తెగుళ్ల కోసం పంటను పరిశీలించండి"),
          "harvest": ("Prepare for harvest", "కోతకు సిద్ధం కండి")}

FERT_SEED = [
 ("Urea", "యూరియా", "46% N", "Nitrogen for leafy growth and tillering", "నత్రజని - ఆకు పెరుగుదల, పిలకలు", "Do not apply on standing water; avoid over-use; keep away from seed.", "నిలిచిన నీటిలో వేయవద్దు; అధికంగా వేయవద్దు; విత్తనానికి తగలకుండా చూడండి."),
 ("DAP", "డీఏపీ", "18% N – 46% P2O5", "Phosphorus for roots and early growth", "భాస్వరం - వేర్లు, తొలి పెరుగుదల", "Place in soil, not touching seed; store dry.", "మట్టిలో వేయండి, విత్తనానికి తగలకూడదు; పొడిగా నిల్వ చేయండి."),
 ("MOP", "ఎంఓపీ (పొటాష్)", "60% K2O", "Potassium for grain/fruit quality and stress tolerance", "పొటాషియం - నాణ్యత, ఒత్తిడి తట్టుకోవడం", "Apply on moist soil; avoid direct contact with seedlings.", "తేమ నేలలో వేయండి; మొలకలకు తగలనివ్వకండి."),
 ("SSP", "సింగిల్ సూపర్ ఫాస్ఫేట్", "16% P2O5 + sulphur + calcium", "Phosphorus with sulphur and calcium (useful for groundnut, pulses, oilseeds)", "భాస్వరంతో పాటు గంధకం, కాల్షియం", "Apply as basal; keep dry.", "ప్రాథమిక ఎరువుగా వేయండి; పొడిగా ఉంచండి."),
 ("Zinc sulphate", "జింక్ సల్ఫేట్", "21% or 33% Zn (grade varies)", "Corrects zinc deficiency (common in paddy)", "జింక్ లోపం సవరణ (వరిలో సాధారణం)", "Do not mix with phosphate fertilizers in the bag; use only if soil test/symptoms indicate.", "ఫాస్ఫేట్ ఎరువులతో కలపవద్దు; భూసార పరీక్ష/లక్షణాల ప్రకారమే వాడండి."),
 ("Gypsum", "జిప్సం", "Calcium + sulphur", "Calcium and sulphur for groundnut pod filling", "వేరుశనగ కాయల కోసం కాల్షియం, గంధకం", "Apply near the plant base at flowering on moist soil.", "పూత దశలో తేమ నేలలో మొక్క మొదళ్ల దగ్గర వేయండి."),
]

def get_crop(key): return CROPS.get(key)

def build_plan(crop_key, planting, duration):
    """Returns stages (day ranges), tasks, fertilizer schedule rows scaled to the entered duration."""
    c = CROPS[crop_key]; stages, tasks, ferts = [], [], []
    for k, a, b, en, te in c["stages"]:
        stages.append(dict(stage_key=k, name_en=en, name_te=te, start_day=round(a * duration), end_day=round(b * duration)))
    for frac, typ, en, te, prods in c["tasks"]:
        due = planting + timedelta(days=round(frac * duration))
        if typ == "fertilizer":
            ferts.append(dict(stage_key=stage_at(crop_key, round(frac * duration), duration)["stage_key"], due_date=due, products=prods, note_en=en + ". " + DOSE_EN, note_te=te + ". " + DOSE_TE))
        tasks.append(dict(task_type=typ, title_en=en, title_te=te, due_date=due))
    d = 15
    while d < duration * 0.9:
        tasks.append(dict(task_type="inspection", title_en=COMMON["inspection"][0], title_te=COMMON["inspection"][1], due_date=planting + timedelta(days=d))); d += 15
    tasks.append(dict(task_type="harvest", title_en=COMMON["harvest"][0], title_te=COMMON["harvest"][1], due_date=planting + timedelta(days=round(duration * 0.93))))
    return stages, tasks, ferts

def stage_at(crop_key, day, duration):
    c = CROPS[crop_key]; f = max(0, day) / max(1, duration)
    for k, a, b, en, te in c["stages"]:
        if a <= f < b: return dict(stage_key=k, name_en=en, name_te=te)
    k, a, b, en, te = c["stages"][-1]; return dict(stage_key=k, name_en=en, name_te=te)

def progress(crop_key, planting, duration, today=None):
    today = today or date.today(); elapsed = (today - planting).days
    pct = max(0, min(100, round(100 * elapsed / duration)))
    st = stage_at(crop_key, elapsed, duration) if elapsed >= 0 else dict(stage_key="not_started", name_en="Not planted yet", name_te="ఇంకా నాటలేదు")
    return dict(days_elapsed=elapsed, days_remaining=max(0, duration - elapsed), percent=pct, stage=st,
                harvest_from=(planting + timedelta(days=round(duration * .93))).isoformat(), harvest_to=(planting + timedelta(days=duration + 7)).isoformat(),
                overdue=elapsed > duration + 7)

def irrigation_advice(crop_key, planting, duration, soil, method, forecast=None, sensor_moisture=None):
    """Rule-based guidance. NOT a measurement of soil moisture. sensor_moisture (0-100 %) used only if the farmer supplies it."""
    c = CROPS[crop_key]; p = progress(crop_key, planting, duration); st = p["stage"]["stage_key"]
    crit = st in c["critical"]; en, te, level = [], [], "normal"
    rain_soon = False
    if forecast:
        nxt = forecast["daily"][:2]
        rain_soon = any((d["rain_prob"] or 0) >= 60 or (d["rain_mm"] or 0) >= 10 for d in nxt)
    if rain_soon:
        en.append("Rain is likely in the next 2 days (a probability, not a guarantee). Consider delaying irrigation and check the field after rain."); te.append("రాబోయే 2 రోజుల్లో వర్షం పడే అవకాశం ఉంది (ఇది అంచనా మాత్రమే). నీరు పెట్టడం వాయిదా వేసి, వర్షం తర్వాత పొలం చూడండి."); level = "wait"
    if sensor_moisture is not None:
        if sensor_moisture < 30: en.append(f"Your sensor reading ({sensor_moisture}%) is low - irrigate."); te.append(f"మీ సెన్సార్ రీడింగ్ ({sensor_moisture}%) తక్కువగా ఉంది - నీరు పెట్టండి."); level = "irrigate"
        elif sensor_moisture > 60: en.append(f"Your sensor reading ({sensor_moisture}%) is high - no irrigation needed now."); te.append(f"మీ సెన్సార్ రీడింగ్ ({sensor_moisture}%) ఎక్కువగా ఉంది - ఇప్పుడు నీరు అవసరం లేదు."); level = "wait"
    else:
        en.append("No soil-moisture sensor data. Check by hand: dig 5-10 cm; if soil does not hold shape when squeezed, it is dry."); te.append("సెన్సార్ డేటా లేదు. చేత్తో పరీక్షించండి: 5-10 సెం.మీ. తవ్వి మట్టిని నొక్కినప్పుడు ముద్ద కట్టకపోతే పొడిగా ఉంది.")
    if crit and not rain_soon:
        en.append(f"This is a water-critical stage ({p['stage']['name_en']}). Avoid water stress."); te.append(f"ఇది నీరు అత్యంత అవసరమైన దశ ({p['stage']['name_te']}). నీటి ఎద్దడి రానివ్వకండి."); level = level if level == "irrigate" else "irrigate_if_dry"
    if soil in ("sandy", "red"): en.append("Light soils dry faster - shorter, more frequent irrigation works better."); te.append("తేలిక నేలలు త్వరగా ఆరిపోతాయి - తక్కువ నీరు, తరచుగా పెట్టడం మంచిది.")
    if soil == "black": en.append("Black soil holds water longer - avoid over-irrigation and waterlogging."); te.append("నల్ల నేల నీటిని ఎక్కువసేపు పట్టి ఉంచుతుంది - ఎక్కువ నీరు, నీరు నిలవడం నివారించండి.")
    if method == "drip": en.append("Drip: run in short cycles and check emitters for blockage."); te.append("డ్రిప్: తక్కువ సమయం పాటు నడపండి; డ్రిప్పర్లు మూసుకోలేదని చూడండి.")
    if method == "flood": en.append("Flood irrigation uses most water - consider alternate wetting/drying (paddy) or furrow irrigation where suitable."); te.append("పారుదల పద్ధతిలో నీరు ఎక్కువ ఖర్చవుతుంది - వరిలో తడి-ఆరబెట్టు పద్ధతి లేదా కాలువల పద్ధతి పరిశీలించండి.")
    en.append("Irrigate in early morning or evening to reduce evaporation."); te.append("ఉదయం లేదా సాయంత్రం నీరు పెట్టండి - ఆవిరి నష్టం తగ్గుతుంది.")
    return dict(level=level, stage=p["stage"], water_critical=crit, advice_en=en, advice_te=te)

# ---- crop recommendation (rule-based, transparent; NOT a trained model) ----
SOIL_LABEL = {"black": ("Black / dark soil", "నల్ల / ముదురు నేల"), "red": ("Red soil", "ఎర్ర నేల"), "sandy": ("Light / sandy soil", "ఇసుక / తేలిక నేల"), "loamy": ("Loamy / brown soil", "ఒండ్రు / గోధుమ రంగు నేల"), "clay": ("Clay soil", "బంకమట్టి నేల")}
def recommend(season, water, soil, district, state):
    out = []
    for key, c in CROPS.items():
        if key == "tomato" and season == "summer" and water == "rainfed": continue
        score, why_en, why_te = 0, [], []
        if season in c["seasons"]: score += 3; why_en.append(f"Normally grown in the {season} season"); why_te.append("ఈ సీజన్‌లో సాధారణంగా సాగు చేస్తారు")
        else: continue
        order = ["rainfed", "limited", "assured"]
        need, have = order.index(c["water"]), order.index(water) if water in order else 1
        if have >= need: score += 2; why_en.append("Your water availability is enough for this crop"); why_te.append("మీ నీటి లభ్యత ఈ పంటకు సరిపోతుంది")
        elif need - have == 1: score += 0; why_en.append("Needs more water than you have - risk of stress"); why_te.append("మీ దగ్గర ఉన్నదానికంటే ఎక్కువ నీరు కావాలి - ఎండిపోయే ప్రమాదం")
        else: score -= 3; why_en.append("Needs much more water than you have"); why_te.append("మీ దగ్గర ఉన్నదానికంటే చాలా ఎక్కువ నీరు కావాలి")
        if soil and soil in c["soils"]: score += 2; why_en.append(f"Suits {SOIL_LABEL[soil][0].lower()}" if soil in SOIL_LABEL else "Suits your soil"); why_te.append(f"{SOIL_LABEL[soil][1]}కు అనుకూలం" if soil in SOIL_LABEL else "మీ నేలకు అనుకూలం")
        if district and district in c["towns"]: score += 1; why_en.append(f"Traditionally grown in {district}"); why_te.append(f"{district}లో సంప్రదాయంగా పండిస్తారు")
        out.append(dict(crop_key=key, crop_en=c["en"], crop_te=c["te"], score=score, typical_duration_days=c["duration"], why_en=why_en, why_te=why_te))
    return sorted(out, key=lambda x: -x["score"])[:5]



def irrigation_plan(crop_key, days, duration, soil=None, method=None, forecast=None, sensor_moisture=None):
    """Stage-by-stage irrigation plan from 'days since planting'. Rule-based guidance only - no water volumes are invented."""
    c = CROPS[crop_key]
    planting = date.today() - timedelta(days=days)
    stages = []
    for key, a, b, en, te in c["stages"]:
        s, e = round(a * duration), round(b * duration)
        critical = key in c["critical"]
        status = "past" if days >= e else ("current" if days >= s else "upcoming")
        if critical:
            tips_en = ["Water-critical stage: do not let the crop face water stress. Check the soil by hand regularly and irrigate if it is dry (wait if rain is forecast)."]
            tips_te = ["నీరు అత్యంత అవసరమైన దశ: పంటకు నీటి ఎద్దడి రానివ్వకండి. తరచూ చేత్తో నేల తేమ చూసి, పొడిగా ఉంటే నీరు పెట్టండి (వర్షం అంచనా ఉంటే వేచి ఉండండి)."]
        elif b == 1:
            tips_en = ["Reduce irrigation as the crop matures and stop before harvest, as per local advice."]
            tips_te = ["పంట పక్వానికి వచ్చేకొద్దీ నీటి తడులు తగ్గించండి; కోతకు ముందు ఆపండి (స్థానిక సలహా ప్రకారం)."]
        else:
            tips_en = ["Lower water need: irrigate only when the soil is dry; avoid waterlogging."]
            tips_te = ["నీటి అవసరం తక్కువ: నేల పొడిగా ఉన్నప్పుడే నీరు పెట్టండి; నీరు నిలవకుండా చూడండి."]
        if crop_key == "paddy" and b < 1:
            tips_en.append("Paddy: keep a thin layer of standing water and do not let the field crack."); tips_te.append("వరి: పొలంలో పల్చగా నీరు ఉంచండి; నేల నెర్రెలు విడవనివ్వకండి.")
        for frac, typ, ten, tte, _ in c["tasks"]:
            if typ == "irrigation":
                d = round(frac * duration)
                if s <= d < e or (b == 1 and d >= s):
                    tips_en.append(ten); tips_te.append(tte)
        stages.append(dict(stage_key=key, name_en=en, name_te=te, start_day=s, end_day=e, start_date=(planting + timedelta(days=s)).isoformat(),
                           end_date=(planting + timedelta(days=e)).isoformat(), critical=critical, status=status, tips_en=tips_en, tips_te=tips_te))
    key_dates = []
    for frac, typ, ten, tte, _ in c["tasks"]:
        if typ == "irrigation":
            d = round(frac * duration)
            key_dates.append(dict(date=(planting + timedelta(days=d)).isoformat(), days_from_now=d - days, en=ten, te=tte))
    key_dates.sort(key=lambda x: x["date"])
    now = irrigation_advice(crop_key, planting, duration, soil, method, forecast, sensor_moisture)
    return dict(crop_key=crop_key, crop_en=c["en"], crop_te=c["te"], day=days, duration=duration, planting_date=planting.isoformat(), past_duration=days > duration,
                now=now, stages=stages, key_dates=key_dates,
                note_en="Guidance only (no water volumes). Check the soil by hand and follow local advice for your variety and soil.",
                note_te="ఇది సూచన మాత్రమే (నీటి పరిమాణం ఇవ్వలేదు). చేత్తో నేల తేమ చూసి, మీ రకం, నేల కోసం స్థానిక సలహా పాటించండి.")