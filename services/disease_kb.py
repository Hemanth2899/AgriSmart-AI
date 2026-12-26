"""
AgriSmart AI - Disease Knowledge Base


Short, general disease guidance for supported crops.
English and Telugu descriptions.
No pesticide doses are provided.
Always confirm products and doses with the local Agriculture Officer,
KVK, PJTSAU, ANGRAU, or ICAR advisories.
"""


KB = {
    # ==================== PADDY ====================


    "paddy__blast": dict(
        en="Rice blast",
        te="వరి అగ్గి తెగులు (బ్లాస్ట్)",
        sym_en="Spindle/diamond-shaped spots with grey centre on leaves; neck rot at panicle.",
        sym_te="ఆకులపై కంటి ఆకారపు మచ్చలు, బూడిద రంగు మధ్యభాగం; కంకి మెడ విరగడం.",
        tr_en="Avoid excess nitrogen. Contact your agriculture officer for the recommended fungicide and timing for your variety.",
        tr_te="నత్రజని ఎక్కువ వేయవద్దు. మీ రకానికి సరైన శిలీంద్రనాశిని, సమయం కోసం వ్యవసాయ అధికారిని సంప్రదించండి.",
        pv_en="Use resistant varieties, balanced fertilizer, avoid dense planting, remove weeds/stubble.",
        pv_te="నిరోధక రకాలు, సమతుల్య ఎరువులు, దట్టంగా నాటవద్దు, కలుపు/కొయ్యకాలు తొలగించండి."
    ),


    "paddy__bacterial_leaf_blight": dict(
        en="Bacterial leaf blight",
        te="బ్యాక్టీరియా ఆకు ఎండు తెగులు",
        sym_en="Yellow-white stripes from leaf tips drying downwards; wavy margins.",
        sym_te="ఆకు కొన నుండి పసుపు-తెలుపు చారలు కిందికి ఎండటం; అంచులు అలలుగా ఉండటం.",
        tr_en="Drain field water, stop nitrogen top-dressing until recovery, and consult your agriculture officer for bactericide advice.",
        tr_te="పొలంలో నీరు తీసివేయండి, కోలుకునే వరకు నత్రజని వేయవద్దు, బ్యాక్టీరియా నివారణ సలహాకు వ్యవసాయ అధికారిని సంప్రదించండి.",
        pv_en="Clean seed, resistant varieties, balanced N, avoid flooding after storms.",
        pv_te="శుభ్రమైన విత్తనం, నిరోధక రకాలు, సమతుల్య నత్రజని, తుఫాను తర్వాత నీరు నిలవనివ్వకండి."
    ),


    "paddy__bacterial_leaf_streak": dict(
        en="Bacterial leaf streak",
        te="బ్యాక్టీరియా ఆకు చారల తెగులు",
        sym_en="Narrow, dark-green to yellow-orange translucent streaks between leaf veins with tiny yellow bacterial beads.",
        sym_te="ఆకు ఈనెల మధ్య సన్నని, పసుపు-నారింజ రంగు పారదర్శక చారలు మరియు చిన్న పసుపు బిందువులు.",
        tr_en="Drain excess water, avoid nitrogen top-dressing, and consult your agriculture officer for bactericide advice.",
        tr_te="అదనపు నీరు తీసివేయండి, నత్రజని వేయడం ఆపండి, బ్యాక్టీరియా నివారణకు వ్యవసాయ అధికారిని సంప్రదించండి.",
        pv_en="Use certified clean seed, balanced nitrogen, and avoid clipping seedling tips during transplanting.",
        pv_te="ధృవీకరించిన విత్తనం వాడండి, సమతుల్య నత్రజని, నాటేటప్పుడు నారు కొనలు కత్తిరించవద్దు."
    ),


    "paddy__brown_spot": dict(
        en="Brown spot",
        te="గోధుమ రంగు మచ్చ తెగులు",
        sym_en="Round to oval brown spots with yellow halo on leaves.",
        sym_te="ఆకులపై పసుపు వలయంతో గుండ్రని గోధుమ మచ్చలు.",
        tr_en="Often linked to nutrient-poor soil/water stress. Correct nutrition per soil test and consult your officer for fungicide advice.",
        tr_te="పోషక లోపం/నీటి ఒత్తిడితో ముడిపడి ఉంటుంది. భూసార పరీక్ష ప్రకారం పోషణ సరిచేసి, శిలీంద్రనాశిని సలహా అడగండి.",
        pv_en="Seed treatment, balanced fertilizer including potash, avoid water stress.",
        pv_te="విత్తన శుద్ధి, పొటాష్‌తో సమతుల్య ఎరువులు, నీటి ఎద్దడి రానివ్వకండి."
    ),


    "paddy__sheath_blight": dict(
        en="Sheath blight",
        te="పొట్ట కుళ్లు తెగులు",
        sym_en="Oval greenish-grey lesions with dark brown borders on leaf sheath near water level.",
        sym_te="నీటి మట్టం దగ్గర ఆకు తొడిమపై ఓవల్ బూడిద-ఆకుపచ్చ మచ్చలు.",
        tr_en="Reduce plant density and excess nitrogen; consult your officer for fungicide advice.",
        tr_te="దట్టమైన నాటు, అధిక నత్రజని తగ్గించండి; శిలీంద్రనాశిని సలహా అడగండి.",
        pv_en="Wider spacing, remove weeds and infected stubble.",
        pv_te="ఎక్కువ దూరంలో నాటండి, కలుపు, తెగులు సోకిన కొయ్యకాలు తొలగించండి."
    ),


    "paddy__tungro": dict(
        en="Rice tungro virus",
        te="వరి టుంగ్రో వైరస్ తెగులు",
        sym_en="Yellow-orange discoloration starting from leaf tips, stunted growth, and reduced tillering.",
        sym_te="ఆకు కొనల నుండి పసుపు-నారింజ రంగు మారడం, మొక్క పెరుగుదల మరియు పిలకలు తగ్గడం.",
        tr_en="Uproot and destroy infected plants early; consult your agriculture officer to manage green leafhopper vectors.",
        tr_te="తెగులు సోకిన మొక్కలను ముందే పీకి నాశనం చేయండి; పచ్చ దీపపు పురుగుల నివారణకు అధికారిని సంప్రదించండి.",
        pv_en="Use resistant varieties, synchronous planting, and weed control around bunds.",
        pv_te="నిరోధక రకాలు, ఒకే సమయంలో నాట్లు, గట్లపై కలుపు నివారణ."
    ),


    # ==================== COTTON ====================


    "cotton__leaf_curl": dict(
        en="Cotton leaf curl disease (whitefly-borne virus)",
        te="పత్తి ఆకు ముడత వైరస్ (తెల్లదోమ ద్వారా)",
        sym_en="Upward/downward curling, thickened veins, stunted plants.",
        sym_te="ఆకులు ముడుచుకోవడం, ఈనెలు మందంగా మారడం, మొక్క పెరుగుదల ఆగడం.",
        tr_en="No cure once infected. Remove badly affected plants and manage whitefly as advised by your agriculture officer.",
        tr_te="సోకిన తర్వాత నివారణ లేదు. తీవ్రంగా సోకిన మొక్కలను తొలగించి, తెల్లదోమ నివారణపై వ్యవసాయ అధికారి సలహా పాటించండి.",
        pv_en="Tolerant hybrids, early sowing, control weeds hosting whitefly.",
        pv_te="సహన హైబ్రిడ్లు, ముందస్తు విత్తనం, తెల్లదోమకు ఆశ్రయమిచ్చే కలుపు నివారణ."
    ),


    "cotton__bacterial_blight": dict(
        en="Bacterial blight",
        te="పత్తి బ్యాక్టీరియా అంగుళాకార తెగులు",
        sym_en="Angular water-soaked spots turning brown, may affect bolls.",
        sym_te="కోణాకార నీటిలో నానినట్టు మచ్చలు, గోధుమ రంగులోకి మారతాయి; కాయలకూ సోకవచ్చు.",
        tr_en="Avoid overhead irrigation and work in wet fields; consult your officer for copper-based/bactericide advice.",
        tr_te="పైనుండి నీరు చల్లడం, తడి పొలంలో పని మానండి; రాగి ఆధారిత మందుల సలహాకు అధికారిని సంప్రదించండి.",
        pv_en="Certified seed, crop rotation, destroy crop residue.",
        pv_te="ధృవీకరించిన విత్తనం, పంట మార్పిడి, పంట అవశేషాలు నాశనం."
    ),


    "cotton__grey_mildew": dict(
        en="Grey mildew (Dahiya disease)",
        te="పత్తి బూడిద తెగులు (దహియా)",
        sym_en="Irregular angular pale spots on older leaves with whitish-grey powdery growth underneath.",
        sym_te="పాత ఆకులపై కోణాకార మచ్చలు మరియు ఆకు అడుగున తెల్లటి-బూడిద పొడి లాంటి పెరుగుదల.",
        tr_en="Avoid excessive vegetative growth and consult your agriculture officer for recommended fungicide spray.",
        tr_te="అధిక శాఖీయ పెరుగుదలను తగ్గించి, వ్యవసాయ అధికారి సూచించిన శిలీంద్రనాశిని పిచికారీ చేయండి.",
        pv_en="Proper plant spacing, balanced fertilizer, and crop rotation.",
        pv_te="సరైన ఎడం, సమతుల్య ఎరువులు మరియు పంట మార్పిడి."
    ),


    # ==================== CHILLI ====================


    "chilli__anthracnose": dict(
        en="Anthracnose (die-back / fruit rot)",
        te="మిరప ఆంత్రాక్నోస్ (కొమ్మ ఎండు / కాయ కుళ్లు)",
        sym_en="Sunken dark spots on ripe fruits, die-back of twigs.",
        sym_te="పక్వ కాయలపై లోతైన నల్ల మచ్చలు, కొమ్మలు ఎండిపోవడం.",
        tr_en="Remove infected fruits/twigs; consult your officer for fungicide advice, especially in humid weather.",
        tr_te="సోకిన కాయలు/కొమ్మలు తొలగించండి; తేమ వాతావరణంలో శిలీంద్రనాశిని సలహా అడగండి.",
        pv_en="Healthy seed, seed treatment, avoid water splash, crop rotation.",
        pv_te="ఆరోగ్యకరమైన విత్తనం, విత్తన శుద్ధి, నీటి చిమ్మడం తగ్గించండి, పంట మార్పిడి."
    ),


    "chilli__leaf_curl": dict(
        en="Chilli leaf curl (thrips/mite/virus complex)",
        te="మిరప ఆకు ముడత",
        sym_en="Leaves curl upward/downward and shrink; poor flowering.",
        sym_te="ఆకులు ముడుచుకుని చిన్నవి కావడం; పూత తగ్గడం.",
        tr_en="Identify the cause (thrips, mites, or virus) with your agriculture officer before spraying.",
        tr_te="మందు కొట్టే ముందు కారణం (తామర పురుగులు, నల్లి, వైరస్) వ్యవసాయ అధికారితో నిర్ధారించుకోండి.",
        pv_en="Healthy nursery, remove infected plants early, border crops.",
        pv_te="ఆరోగ్యకరమైన నారుమడి, సోకిన మొక్కలు ముందే తొలగించడం, సరిహద్దు పంటలు."
    ),


    "chilli__powdery_mildew": dict(
        en="Chilli powdery mildew",
        te="మిరప బూడిద తెగులు",
        sym_en="White powdery coating on the underside of leaves, yellow patches on top, followed by premature leaf drop.",
        sym_te="ఆకుల అడుగు భాగంలో తెల్లటి పొడి పూత, పైన పసుపు మచ్చలు ఏర్పడి ఆకులు రాలిపోవడం.",
        tr_en="Consult your agriculture officer for sulfur or systemic fungicide spray at early symptom onset.",
        tr_te="లక్షణాలు ప్రారంభంలోనే గంధకం లేదా శిలీంద్రనాశిని పిచికారీ కోసం అధికారిని సంప్రదించండి.",
        pv_en="Avoid dense planting, ensure good air circulation, and remove crop debris.",
        pv_te="దట్టంగా నాటవద్దు, గాలి బాగా ఆడేలా చూడండి, పంట అవశేషాలు తొలగించండి."
    ),


    # ==================== GROUNDNUT ====================


    "groundnut__early_leaf_spot": dict(
        en="Early leaf spot",
        te="వేరుశనగ ముందస్తు ఆకు మచ్చ",
        sym_en="Brown spots with yellow halo on upper leaf surface.",
        sym_te="ఆకు పైభాగంలో పసుపు వలయంతో గోధుమ మచ్చలు.",
        tr_en="Consult your officer for fungicide timing; remove severely infected leaves.",
        tr_te="శిలీంద్రనాశిని సమయం కోసం వ్యవసాయ అధికారిని సంప్రదించండి.",
        pv_en="Crop rotation, resistant varieties, destroy residues.",
        pv_te="పంట మార్పిడి, నిరోధక రకాలు, అవశేషాల నాశనం."
    ),


    "groundnut__late_leaf_spot": dict(
        en="Late leaf spot",
        te="వేరుశనగ ఆలస్య ఆకు మచ్చ",
        sym_en="Dark brown to black spots, mostly on underside of leaves.",
        sym_te="ఆకు అడుగు భాగంలో ముదురు గోధుమ-నల్ల మచ్చలు.",
        tr_en="Consult your officer for fungicide timing.",
        tr_te="శిలీంద్రనాశిని సమయం కోసం వ్యవసాయ అధికారిని సంప్రదించండి.",
        pv_en="Rotation, resistant varieties, destroy residues.",
        pv_te="పంట మార్పిడి, నిరోధక రకాలు, అవశేషాల నాశనం."
    ),


    "groundnut__rust": dict(
        en="Groundnut rust",
        te="వేరుశనగ తుప్పు తెగులు",
        sym_en="Orange-red raised pustules on the lower leaf surface that rupture to release reddish-brown spores.",
        sym_te="ఆకుల అడుగు భాగంలో నారింజ-ఎరుపు రంగు పొక్కులు ఏర్పడి, పగిలినప్పుడు గోధుమ-ఎరుపు బీజాంశాలు కనిపిస్తాయి.",
        tr_en="Consult your agriculture officer for recommended fungicide and timing.",
        tr_te="సరైన శిలీంద్రనాశిని మరియు పిచికారీ సమయం కోసం వ్యవసాయ అధికారిని సంప్రదించండి.",
        pv_en="Practice crop rotation, use healthy seed, and destroy infected crop residues.",
        pv_te="పంట మార్పిడి పాటించండి, ఆరోగ్యకరమైన విత్తనం వాడండి, తెగులు సోకిన పంట అవశేషాలను తొలగించండి."
    ),


    # ==================== TOMATO ====================


    "tomato__yellow_leaf_curl": dict(
        en="Tomato yellow leaf curl virus",
        te="టమాటా పసుపు ఆకు ముడత వైరస్",
        sym_en="Upward curling of leaf margins, yellowing between veins, severe stunting, and flower drop.",
        sym_te="ఆకుల అంచులు పైకి ముడుచుకోవడం, పసుపు రంగులోకి మారడం, మొక్క పెరుగుదల ఆగి పూత రాలిపోవడం.",
        tr_en="Remove infected plants immediately and consult your agriculture officer to control whiteflies.",
        tr_te="తెగులు సోకిన మొక్కలను వెంటనే తొలగించి, తెల్లదోమ నివారణకు అధికారిని సంప్రదించండి.",
        pv_en="Use virus-tolerant hybrids, insect-proof nursery nets, and yellow sticky traps.",
        pv_te="వైరస్ తట్టుకునే హైబ్రిడ్లు, నారుమడికి వలలు మరియు పసుపు జిగురు అట్టలు వాడండి."
    ),


    # ==================== TURMERIC ====================


    "turmeric__rhizome_rot": dict(
        en="Turmeric rhizome rot",
        te="పసుపు దుంప కుళ్లు తెగులు",
        sym_en="Yellowing of lower leaves starting from margins, water-soaked soft rot at collar/base, and decaying rhizomes.",
        sym_te="కింది ఆకుల అంచుల నుండి పసుపు రంగులోకి మారడం, మొక్క మొదలు మెత్తబడి దుంపలు కుళ్లిపోవడం.",
        tr_en="Improve field drainage immediately, remove rotted clumps, and consult your agriculture officer for fungicide drenching.",
        tr_te="వెంటనే పొలంలో మురుగునీరు పోయేలా చూడండి, కుళ్లిన దుంపలను తొలగించి అధికారి సలహాతో మందు వేయండి.",
        pv_en="Select disease-free seed rhizomes, treat seed before planting, use raised beds, and avoid waterlogging.",
        pv_te="తెగులు లేని విత్తన దుంపలు ఎంచుకోండి, విత్తన శుద్ధి చేయండి, ఎత్తు మడులపై నాటండి, నీరు నిలవనివ్వకండి."
    ),


    "turmeric__leaf_blotch": dict(
        en="Turmeric leaf blotch",
        te="పసుపు ఆకు మచ్చ తెగులు",
        sym_en="Small oval or rectangular brown spots on upper leaves that coalesce into yellow-brown blotches and dry up.",
        sym_te="ఆకులపై చిన్న దీర్ఘచతురస్రాకార గోధుమ మచ్చలు ఏర్పడి కలిసిపోయి ఆకులు ఎండిపోవడం.",
        tr_en="Remove severely affected leaves and consult your agriculture officer for recommended foliar fungicide spray.",
        tr_te="తీవ్రంగా తెగులు సోకిన ఆకులను తొలగించి, వ్యవసాయ అధికారి సూచించిన శిలీంద్రనాశిని పిచికారీ చేయండి.",
        pv_en="Use healthy seed rhizomes, maintain proper spacing, and destroy infected crop debris after harvest.",
        pv_te="ఆరోగ్యకరమైన విత్తన దుంపలు వాడండి, సరైన ఎడం ఉంచండి, కోత తర్వాత తెగులు ఆకులను నాశనం చేయండి."
    ),


    "turmeric__leaf_spot": dict(
        en="Turmeric leaf spot",
        te="పసుపు ఆకు కంటి మచ్చ తెగులు",
        sym_en="Elliptical or oblong brown spots with grey centers and yellow halos on leaves, leading to drying of foliage.",
        sym_te="ఆకులపై బూడిద రంగు మధ్యభాగం, పసుపు వలయంతో పొడవైన గోధుమ మచ్చలు ఏర్పడి ఆకులు ఎండిపోవడం.",
        tr_en="Prune heavily spotted leaves and consult your agriculture officer for timely fungicide protection.",
        tr_te="ఎక్కువ మచ్చలు ఉన్న ఆకులను కత్తిరించి, శిలీంద్రనాశిని పిచికారీ కోసం అధికారిని సంప్రదించండి.",
        pv_en="Grow tolerant varieties, avoid excess shade/humidity, and practice crop rotation.",
        pv_te="తట్టుకునే రకాలు సాగు చేయండి, అధిక నీడ/తేమ తగ్గించండి, పంట మార్పిడి పాటించండి."
    ),
}




# ==================== LOOKUP FUNCTION ====================


def lookup(crop, disease):


    if not disease:
        disease = "healthy"


    c = str(crop).strip().lower()
    d = str(disease).strip().lower().replace(" ", "_")


    # Healthy crop response
    if d == "healthy":
        return dict(
            en="Healthy",
            te="ఆరోగ్యంగా ఉంది",
            sym_en="No visible disease symptoms in this photo.",
            sym_te="ఈ ఫోటోలో తెగులు లక్షణాలు కనిపించలేదు.",
            tr_en="No treatment needed. Keep monitoring every few days.",
            tr_te="చికిత్స అవసరం లేదు. కొన్ని రోజులకోసారి పరిశీలించండి.",
            pv_en="Balanced nutrition, correct irrigation, field hygiene.",
            pv_te="సమతుల్య పోషణ, సరైన నీటి తడులు, పొలం పరిశుభ్రత."
        )


    # Exact disease match
    key = f"{c}__{d}"


    if key in KB:
        return KB[key]


    # Partial disease-name matching for the selected crop
    prefix = f"{c}__"


    for key, val in KB.items():


        if key.startswith(prefix):


            sub = key[len(prefix):]


            if d in sub or sub in d:
                return val


    # Generic fallback for unlisted diseases
    nm = d.replace("_", " ").title()


    return dict(
        en=nm,
        te=nm,
        sym_en="See photo; symptoms vary.",
        sym_te="లక్షణాలు మారవచ్చు.",
        tr_en="Show affected plants to your Mandal Agriculture Officer / KVK for treatment advice.",
        tr_te="చికిత్స సలహా కోసం ప్రభావిత మొక్కలను మండల వ్యవసాయ అధికారికి / KVKకి చూపించండి.",
        pv_en="Field hygiene, crop rotation, balanced nutrition.",
        pv_te="పొలం పరిశుభ్రత, పంట మార్పిడి, సమతుల్య పోషణ."
    )




# ==================== TESTING ====================


if __name__ == "__main__":


    result = lookup("paddy", "blast")


    print("Disease:", result["en"])
    print("Telugu:", result["te"])
    print("Symptoms:", result["sym_en"])
    print("Treatment:", result["tr_en"])
    print("Prevention:", result["pv_en"])