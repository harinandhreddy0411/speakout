"""Spoken replies in English, Hindi and Telugu.

Every sentence SpeakOut speaks lives here, so a Hindi or Telugu user hears a full sentence in
their own language (only bill names, bank names and the fixed command words stay as they are).

REVIEW NOTE: the English text is the reference. The Hindi and Telugu text should be read once by
a native speaker before a public demo.
"""

from __future__ import annotations

from typing import Any

SUPPORTED_LANGS = ("en", "hi", "te")

OR_WORD = {"en": "or", "hi": "या", "te": "లేదా"}

TEMPLATES: dict[str, dict[str, str]] = {
    "cancelled": {
        "en": "Cancelled. You are back on the main screen.",
        "hi": "रद्द कर दिया गया। आप मुख्य स्क्रीन पर वापस आ गए हैं।",
        "te": "రద్దు చేయబడింది. మీరు ప్రధాన స్క్రీన్‌కు తిరిగి వచ్చారు.",
    },
    "ready": {
        "en": "SpeakOut is ready. Ask about your bills or EMIs.",
        "hi": "स्पीकआउट तैयार है। अपने बिल या ईएमआई के बारे में पूछिए।",
        "te": "స్పీక్‌అవుట్ సిద్ధంగా ఉంది. మీ బిల్లులు లేదా ఈఎంఐ గురించి అడగండి.",
    },
    "invalid_confirm": {
        "en": "I did not hear an exact confirmation. Please say 'Confirm pay' or tap the Confirm Payment button, or say 'Cancel'.",
        "hi": "मुझे सही पुष्टि सुनाई नहीं दी। कृपया 'Confirm pay' कहिए, या कन्फर्म पेमेंट बटन दबाइए, या 'Cancel' कहिए।",
        "te": "నాకు సరైన నిర్ధారణ వినిపించలేదు. దయచేసి 'Confirm pay' అని చెప్పండి, లేదా కన్ఫర్మ్ పేమెంట్ బటన్ నొక్కండి, లేదా 'Cancel' అని చెప్పండి.",
    },
    "unknown_biller": {
        "en": "I could not find any bill or EMI for {name} in your ledger.",
        "hi": "आपके लेजर में {name} का कोई बिल या ईएमआई नहीं मिला।",
        "te": "మీ లెడ్జర్‌లో {name} కు సంబంధించిన బిల్లు లేదా ఈఎంఐ కనిపించలేదు.",
    },
    "no_matching_emi": {
        "en": "I could not find a matching EMI in your ledger.",
        "hi": "आपके लेजर में कोई मेल खाती ईएमआई नहीं मिली।",
        "te": "మీ లెడ్జర్‌లో సరిపోయే ఈఎంఐ కనిపించలేదు.",
    },
    "multi_emi": {
        "en": "You have {n} matching EMIs: {names}. Which one do you mean?",
        "hi": "आपकी {n} ईएमआई मेल खाती हैं: {names}। आप किसकी बात कर रहे हैं?",
        "te": "మీకు {n} ఈఎంఐలు సరిపోతున్నాయి: {names}. మీరు ఏది అడుగుతున్నారు?",
    },
    "emi_card_no_tenure": {
        "en": "Your {item} EMI on {biller} is {amt} per month, due on {due}. Remaining tenure months are not listed in this statement.",
        "hi": "{biller} पर आपकी {item} ईएमआई हर महीने {amt} है, देय तिथि {due}। बाकी महीनों की संख्या इस स्टेटमेंट में नहीं दी गई है।",
        "te": "{biller} పై మీ {item} ఈఎంఐ నెలకు {amt}, గడువు తేదీ {due}. మిగిలిన నెలల సంఖ్య ఈ స్టేట్‌మెంట్‌లో ఇవ్వబడలేదు.",
    },
    "emi_card": {
        "en": "Your {item} EMI on {biller} has {months} months left at {amt} per month. It is billed inside your card statement due on {due}.",
        "hi": "{biller} पर आपकी {item} ईएमआई में {months} महीने बाकी हैं, हर महीने {amt}। यह आपके कार्ड स्टेटमेंट में शामिल है, जिसकी देय तिथि {due} है।",
        "te": "{biller} పై మీ {item} ఈఎంఐకి {months} నెలలు మిగిలి ఉన్నాయి, నెలకు {amt}. ఇది మీ కార్డ్ స్టేట్‌మెంట్‌లో కలిపి ఉంది, గడువు తేదీ {due}.",
    },
    "emi_loan": {
        "en": "Your {item} with {lender} has {months} months left at {amt} per month. Next instalment is due on {due}.",
        "hi": "{lender} के साथ आपके {item} में {months} महीने बाकी हैं, हर महीने {amt}। अगली किस्त की तिथि {due} है।",
        "te": "{lender} తో మీ {item} కి {months} నెలలు మిగిలి ఉన్నాయి, నెలకు {amt}. తదుపరి వాయిదా తేదీ {due}.",
    },
    "disambig_again": {
        "en": "I still need to know which one: {names}. Say the item name or say first or second.",
        "hi": "मुझे अभी भी जानना है कि कौन सी: {names}। नाम बताइए, या पहली या दूसरी कहिए।",
        "te": "ఏదో ఇంకా తెలియాలి: {names}. పేరు చెప్పండి, లేదా మొదటిది లేదా రెండవది అని చెప్పండి.",
    },
    "bill_already_paid_period": {
        "en": "Your {biller} ending {last4} is already marked as paid for this cycle.",
        "hi": "आपका {biller} (अंतिम अंक {last4}) इस बिल चक्र के लिए पहले से चुकाया हुआ दर्ज है।",
        "te": "మీ {biller} (చివరి అంకెలు {last4}) ఈ బిల్లింగ్ సైకిల్‌కు ఇప్పటికే చెల్లించినట్లు నమోదు చేయబడింది.",
    },
    "no_unpaid_bills": {
        "en": "You have no unpaid bills due in that period.",
        "hi": "उस अवधि में आपका कोई बकाया बिल नहीं है।",
        "te": "ఆ కాలంలో మీకు చెల్లించాల్సిన బిల్లులు లేవు.",
    },
    "one_bill_due": {
        "en": "Your {biller} ending {last4} has a total due of {amt}, due on {due}. Say 'Pay it' to start payment or 'Ask my son' to share.",
        "hi": "{biller} (अंतिम अंक {last4}) की कुल देय राशि {amt} है, देय तिथि {due}। भुगतान शुरू करने के लिए 'पे करो' कहिए, या परिवार को भेजने के लिए 'बेटा' कहिए।",
        "te": "{biller} (చివరి అంకెలు {last4}) మొత్తం బకాయి {amt}, గడువు తేదీ {due}. చెల్లింపు ప్రారంభించడానికి 'పే చేయి' అని చెప్పండి, లేదా కుటుంబంతో పంచుకోవడానికి 'కొడుకు' అని చెప్పండి.",
    },
    "many_bills_due": {
        "en": "You have {n} bills due: {parts}. Say which bill name you want to pay.",
        "hi": "आपके {n} बिल बाकी हैं: {parts}। जिस बिल का भुगतान करना है उसका नाम बताइए।",
        "te": "మీకు {n} బిల్లులు ఉన్నాయి: {parts}. చెల్లించాల్సిన బిల్లు పేరు చెప్పండి.",
    },
    "bill_part": {
        "en": "{biller} for {amt} due {due}",
        "hi": "{biller} {amt}, देय {due}",
        "te": "{biller} {amt}, గడువు {due}",
    },
    "card_emi_pay": {
        "en": "{item} is a card EMI billed inside your {biller} statement, not a separate payment. Do you want to pay the Total Due of {tot} or Minimum Due of {mn}?",
        "hi": "{item} एक कार्ड ईएमआई है जो आपके {biller} स्टेटमेंट में शामिल है, यह अलग भुगतान नहीं है। क्या आप पूरा बकाया {tot} चुकाना चाहते हैं या मिनिमम बकाया {mn}?",
        "te": "{item} అనేది మీ {biller} స్టేట్‌మెంట్‌లో కలిపి వచ్చే కార్డ్ ఈఎంఐ, ఇది వేరే చెల్లింపు కాదు. మీరు మొత్తం బకాయి {tot} చెల్లిస్తారా, లేదా మినిమమ్ బకాయి {mn} చెల్లిస్తారా?",
    },
    "card_emi_pay_anaphoric": {
        "en": "{item} is billed inside your {biller} bill. Do you want to pay the Total Due of {tot} or Minimum Due of {mn}?",
        "hi": "{item} आपके {biller} बिल में शामिल है। क्या आप पूरा बकाया {tot} चुकाना चाहते हैं या मिनिमम बकाया {mn}?",
        "te": "{item} మీ {biller} బిల్లులో కలిపి ఉంది. మీరు మొత్తం బకాయి {tot} చెల్లిస్తారా, లేదా మినిమమ్ బకాయి {mn} చెల్లిస్తారా?",
    },
    "pay_amount_prompt": {
        "en": "For {biller} ending {last4}, do you want to pay the Total Due of {tot} or Minimum Due of {mn}?",
        "hi": "{biller} (अंतिम अंक {last4}) के लिए, क्या आप पूरा बकाया {tot} चुकाना चाहते हैं या मिनिमम बकाया {mn}?",
        "te": "{biller} (చివరి అంకెలు {last4}) కోసం, మీరు మొత్తం బకాయి {tot} చెల్లిస్తారా, లేదా మినిమమ్ బకాయి {mn} చెల్లిస్తారా?",
    },
    "already_paid_bill": {
        "en": "{biller} is already marked as paid for this cycle.",
        "hi": "{biller} इस बिल चक्र के लिए पहले से चुकाया हुआ दर्ज है।",
        "te": "{biller} ఈ బిల్లింగ్ సైకిల్‌కు ఇప్పటికే చెల్లించినట్లు నమోదు చేయబడింది.",
    },
    "already_paid_loan": {
        "en": "{lender} ({item}) is already marked as paid for this cycle.",
        "hi": "{lender} ({item}) इस बिल चक्र के लिए पहले से चुकाया हुआ दर्ज है।",
        "te": "{lender} ({item}) ఈ బిల్లింగ్ సైకిల్‌కు ఇప్పటికే చెల్లించినట్లు నమోదు చేయబడింది.",
    },
    "which_bill_pay": {
        "en": "Which bill would you like to pay? Please say the biller or item name like HDFC, SBI, BESCOM, TV, Fridge, or Bajaj.",
        "hi": "आप कौन सा बिल चुकाना चाहते हैं? कृपया बिलर या आइटम का नाम बताइए, जैसे HDFC, SBI, BESCOM, टीवी, फ्रिज या बजाज।",
        "te": "మీరు ఏ బిల్లు చెల్లించాలనుకుంటున్నారు? దయచేసి బిల్లర్ లేదా వస్తువు పేరు చెప్పండి, ఉదాహరణకు HDFC, SBI, BESCOM, టీవీ, ఫ్రిజ్ లేదా బజాజ్.",
    },
    "say_bill_first": {
        "en": "Please say which bill you want to pay first.",
        "hi": "कृपया पहले बताइए कि आप कौन सा बिल चुकाना चाहते हैं।",
        "te": "ముందుగా మీరు ఏ బిల్లు చెల్లించాలనుకుంటున్నారో చెప్పండి.",
    },
    "bill_unavailable": {
        "en": "That bill is no longer available.",
        "hi": "वह बिल अब उपलब्ध नहीं है।",
        "te": "ఆ బిల్లు ఇప్పుడు అందుబాటులో లేదు.",
    },
    "amount_type_TOTAL": {"en": "total", "hi": "पूरा बकाया", "te": "మొత్తం బకాయి"},
    "amount_type_MINIMUM": {"en": "minimum", "hi": "मिनिमम बकाया", "te": "మినిమమ్ బకాయి"},
    "amount_type_EMI_INSTALMENT": {"en": "emi instalment", "hi": "ईएमआई किस्त", "te": "ఈఎంఐ వాయిదా"},
    "confirm_prompt": {
        "en": "Please confirm: {atype} payment of {amt} to {biller} due on {due}. Say 'Confirm pay', tap Confirm Payment, say 'Ask my son', or say 'Cancel'.",
        "hi": "कृपया पुष्टि कीजिए: {biller} को {due} तक देय {atype} का भुगतान {amt}। 'Confirm pay' कहिए, कन्फर्म पेमेंट बटन दबाइए, 'बेटा' कहिए, या 'Cancel' कहिए।",
        "te": "దయచేసి నిర్ధారించండి: {biller} కు {due} గడువు గల {atype} చెల్లింపు {amt}. 'Confirm pay' అని చెప్పండి, కన్ఫర్మ్ పేమెంట్ బటన్ నొక్కండి, 'కొడుకు' అని చెప్పండి, లేదా 'Cancel' అని చెప్పండి.",
    },
    "handoff_already_open": {
        "en": "This payment handoff is already open. No duplicate payment was created.",
        "hi": "यह भुगतान हैंडऑफ़ पहले से खुला है। कोई दोहरा भुगतान नहीं बनाया गया।",
        "te": "ఈ చెల్లింపు హ్యాండ్‌ఆఫ్ ఇప్పటికే తెరిచి ఉంది. రెండవసారి చెల్లింపు సృష్టించబడలేదు.",
    },
    "no_payment_waiting": {
        "en": "There is no payment waiting for confirmation. Ask about a bill and say Pay first.",
        "hi": "पुष्टि के लिए कोई भुगतान प्रतीक्षा में नहीं है। पहले किसी बिल के बारे में पूछिए और 'पे करो' कहिए।",
        "te": "నిర్ధారణ కోసం ఎదురుచూస్తున్న చెల్లింపు ఏదీ లేదు. ముందుగా ఒక బిల్లు గురించి అడిగి 'పే చేయి' అని చెప్పండి.",
    },
    "confirmation_expired": {
        "en": "That payment confirmation expired after 3 minutes for your safety. Please ask to pay again.",
        "hi": "आपकी सुरक्षा के लिए वह भुगतान पुष्टि 3 मिनट बाद समाप्त हो गई। कृपया दोबारा भुगतान के लिए कहिए।",
        "te": "మీ భద్రత కోసం ఆ చెల్లింపు నిర్ధారణ 3 నిమిషాల తర్వాత గడువు ముగిసింది. దయచేసి మళ్లీ చెల్లించమని అడగండి.",
    },
    "bill_updated": {
        "en": "This bill was updated while you were confirming. For safety, confirmation was cancelled. Please check the updated amount first.",
        "hi": "आपके पुष्टि करते समय यह बिल बदल गया। सुरक्षा के लिए पुष्टि रद्द कर दी गई। कृपया पहले नई राशि देख लीजिए।",
        "te": "మీరు నిర్ధారిస్తున్నప్పుడు ఈ బిల్లు మారింది. భద్రత కోసం నిర్ధారణ రద్దు చేయబడింది. దయచేసి ముందుగా కొత్త మొత్తాన్ని చూడండి.",
    },
    "confirmed_handoff": {
        "en": "Confirmed. Payment QR and UPI handoff ready for {biller}, {amt}. Scan the QR code with your UPI app or tap Open UPI App on mobile.",
        "hi": "पुष्टि हो गई। {biller}, {amt} के लिए पेमेंट क्यूआर और यूपीआई हैंडऑफ़ तैयार है। क्यूआर कोड को अपने यूपीआई ऐप से स्कैन कीजिए या मोबाइल पर 'Open UPI App' दबाइए।",
        "te": "నిర్ధారించబడింది. {biller}, {amt} కోసం పేమెంట్ క్యూఆర్ మరియు యూపీఐ హ్యాండ్‌ఆఫ్ సిద్ధంగా ఉంది. క్యూఆర్ కోడ్‌ను మీ యూపీఐ యాప్‌తో స్కాన్ చేయండి లేదా మొబైల్‌లో 'Open UPI App' నొక్కండి.",
    },
    "family_ready": {
        "en": "Ready to share with your family on WhatsApp. Tap Share on WhatsApp to send the exact bill details.",
        "hi": "व्हाट्सऐप पर परिवार के साथ साझा करने के लिए तैयार है। सही बिल विवरण भेजने के लिए 'Share on WhatsApp' दबाइए।",
        "te": "వాట్సాప్‌లో మీ కుటుంబంతో పంచుకోవడానికి సిద్ధంగా ఉంది. ఖచ్చితమైన బిల్లు వివరాలు పంపడానికి 'Share on WhatsApp' నొక్కండి.",
    },
    "no_active_payment": {
        "en": "There is no active payment waiting for confirmation.",
        "hi": "पुष्टि के लिए कोई सक्रिय भुगतान प्रतीक्षा में नहीं है।",
        "te": "నిర్ధారణ కోసం ఎదురుచూస్తున్న చెల్లింపు ఏదీ లేదు.",
    },
    "no_statement_loaded": {
        "en": "No statement is loaded yet. Opening the statement upload picker so you can upload your PDF.",
        "hi": "अभी कोई स्टेटमेंट लोड नहीं है। आप अपना पीडीएफ अपलोड कर सकें इसलिए अपलोड विंडो खोल रहा हूँ।",
        "te": "ఇంకా ఏ స్టేట్‌మెంట్ లోడ్ కాలేదు. మీరు మీ పీడీఎఫ్ అప్‌లోడ్ చేయడానికి అప్‌లోడ్ విండో తెరుస్తున్నాను.",
    },
    "no_month_statement": {
        "en": "I do not have a {month} statement loaded. Available statement period: {available}. You can upload your PDF below.",
        "hi": "मेरे पास {month} का स्टेटमेंट लोड नहीं है। उपलब्ध स्टेटमेंट अवधि: {available}। आप नीचे अपना पीडीएफ अपलोड कर सकते हैं।",
        "te": "నా దగ్గర {month} స్టేట్‌మెంట్ లోడ్ కాలేదు. అందుబాటులో ఉన్న స్టేట్‌మెంట్ కాలం: {available}. మీరు కింద మీ పీడీఎఫ్ అప్‌లోడ్ చేయవచ్చు.",
    },
    "no_matching_statement": {
        "en": "No matching statement found. You can upload your bank PDF below.",
        "hi": "कोई मेल खाता स्टेटमेंट नहीं मिला। आप नीचे अपना बैंक पीडीएफ अपलोड कर सकते हैं।",
        "te": "సరిపోయే స్టేట్‌మెంట్ కనిపించలేదు. మీరు కింద మీ బ్యాంక్ పీడీఎఫ్ అప్‌లోడ్ చేయవచ్చు.",
    },
    "statement_ready": {
        "en": "Your 22-point large-print PDF for {biller} ({period}) is ready. Tap Download Large-Print PDF to print or share with a local print shop.",
        "hi": "{biller} ({period}) का 22-पॉइंट बड़े अक्षरों वाला पीडीएफ तैयार है। प्रिंट करने या प्रिंट की दुकान पर साझा करने के लिए 'Download Large-Print PDF' दबाइए।",
        "te": "{biller} ({period}) కోసం 22-పాయింట్ పెద్ద అక్షరాల పీడీఎఫ్ సిద్ధంగా ఉంది. ప్రింట్ చేయడానికి లేదా ప్రింట్ షాప్‌తో పంచుకోవడానికి 'Download Large-Print PDF' నొక్కండి.",
    },
    "no_intent_first": {
        "en": "I did not catch a bill or EMI question. Please tap and ask about your bills, EMIs, or statements.",
        "hi": "मुझे बिल या ईएमआई का सवाल समझ नहीं आया। कृपया टैप करके अपने बिल, ईएमआई या स्टेटमेंट के बारे में पूछिए।",
        "te": "నాకు బిల్లు లేదా ఈఎంఐ ప్రశ్న అర్థం కాలేదు. దయచేసి ట్యాప్ చేసి మీ బిల్లులు, ఈఎంఐలు లేదా స్టేట్‌మెంట్ల గురించి అడగండి.",
    },
    "no_intent_cards": {
        "en": "I did not catch a bill or EMI question. Tap one of your bills on the screen or ask again.",
        "hi": "मुझे बिल या ईएमआई का सवाल समझ नहीं आया। स्क्रीन पर अपने किसी बिल को टैप कीजिए या दोबारा पूछिए।",
        "te": "నాకు బిల్లు లేదా ఈఎంఐ ప్రశ్న అర్థం కాలేదు. స్క్రీన్‌పై మీ బిల్లుల్లో ఒకదాన్ని ట్యాప్ చేయండి లేదా మళ్లీ అడగండి.",
    },
    # --- payment completion (used by the API layer) ---
    "demo_bill_linked": {
        "en": "Demo biller connected: {biller} ending {last4}. Total due is {amt}, due on {due}.",
        "hi": "डेमो बिलर जुड़ गया: {biller} (अंतिम अंक {last4})। कुल देय राशि {amt} है, देय तिथि {due}।",
        "te": "డెమో బిల్లర్ కలిపారు: {biller} (చివరి అంకెలు {last4}). మొత్తం బకాయి {amt}, గడువు తేదీ {due}.",
    },
    "demo_loan_linked": {
        "en": "Demo loan connected: {item} with {lender}. {months} months left at {amt} per month.",
        "hi": "डेमो लोन जुड़ गया: {lender} के साथ {item}। {months} महीने बाकी हैं, हर महीने {amt}।",
        "te": "డెమో లోన్ కలిపారు: {lender} తో {item}. {months} నెలలు మిగిలి ఉన్నాయి, నెలకు {amt}.",
    },
    "demo_marked_paid": {
        "en": "Marked {biller} as paid for this demo cycle. No real money moved.",
        "hi": "इस डेमो चक्र के लिए {biller} को चुकाया हुआ दर्ज किया गया। कोई असली पैसा नहीं गया।",
        "te": "ఈ డెమో సైకిల్‌కు {biller} చెల్లించినట్లు నమోదు చేయబడింది. నిజమైన డబ్బు ఏదీ కదలలేదు.",
    },
    "demo_already_paid": {
        "en": "{biller} was already marked as paid. Nothing changed.",
        "hi": "{biller} पहले से चुकाया हुआ दर्ज था। कुछ नहीं बदला।",
        "te": "{biller} ఇప్పటికే చెల్లించినట్లు నమోదు అయింది. ఏమీ మారలేదు.",
    },
    "pdf_unlocked": {
        "en": "Statement unlocked for {biller}. Total due is {amt}.",
        "hi": "{biller} का स्टेटमेंट खुल गया। कुल देय राशि {amt} है।",
        "te": "{biller} స్టేట్‌మెంట్ తెరవబడింది. మొత్తం బకాయి {amt}.",
    },
    "session_reset": {
        "en": "Demo reset. Everything is back to the sample data.",
        "hi": "डेमो रीसेट हो गया। सब कुछ सैंपल डेटा पर वापस आ गया है।",
        "te": "డెమో రీసెట్ అయింది. అంతా నమూనా డేటాకు తిరిగి వచ్చింది.",
    },
}

TEMPLATES.update(
    {
        "one_bill_overdue": {
            "en": "Your {biller} ending {last4} is overdue by {days} days. Total due is {amt}, it was due on {due}. Say 'Pay it' to start payment or 'Ask my son' to share.",
            "hi": "आपका {biller} (अंतिम अंक {last4}) {days} दिन से देर पर है। कुल बकाया {amt} है, आखिरी तारीख {due} थी। भुगतान के लिए 'Pay it' कहिए, या 'Ask my son' कहिए।",
            "te": "మీ {biller} ({last4}) {days} రోజులు ఆలస్యమైంది. మొత్తం బకాయి {amt}, చివరి తేదీ {due}. చెల్లింపు కోసం 'Pay it' అనండి, లేదా 'Ask my son' అనండి.",
        },
        "bill_part_overdue": {
            "en": "{biller} for {amt}, {days} days overdue",
            "hi": "{biller}, {amt}, {days} दिन देर",
            "te": "{biller}, {amt}, {days} రోజులు ఆలస్యం",
        },
        "no_overdue_bills": {
            "en": "You have no overdue bills.",
            "hi": "आपका कोई बिल देर से नहीं है।",
            "te": "మీకు ఆలస్యమైన బిల్లులు ఏవీ లేవు.",
        },
        "overdue_only": {
            "en": "Nothing else is due in that period, but these are overdue: {parts}. Say which bill name you want to pay.",
            "hi": "उस अवधि में और कुछ बाकी नहीं है, लेकिन ये बिल देर से हैं: {parts}। जो बिल भरना है उसका नाम बताइए।",
            "te": "ఆ కాలంలో ఇంకేమీ లేదు, కానీ ఈ బిల్లులు ఆలస్యమయ్యాయి: {parts}. ఏ బిల్లు చెల్లించాలో పేరు చెప్పండి.",
        },
        "window_past": {
            "en": "I can only check bills that are due now or coming up, not past dates.",
            "hi": "मैं अभी या आने वाली तारीखों के बिल देख सकता हूँ, पिछली तारीखों के नहीं।",
            "te": "నేను ఇప్పుడు లేదా రాబోయే తేదీల బిల్లులను మాత్రమే చూడగలను, గతంలోని వాటిని కాదు.",
        },
    }
)


def t(lang: str, key: str, **fields: Any) -> str:
    """Look up a spoken sentence. Unknown languages fall back to English."""
    entry = TEMPLATES[key]
    template = entry.get(lang) or entry["en"]
    return template.format(**fields) if fields else template


def join_alternatives(lang: str, names: list[str]) -> str:
    return f" {OR_WORD.get(lang, OR_WORD['en'])} ".join(names)
