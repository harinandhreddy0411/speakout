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
    "check_scam": {
        "en": "Open Scam SMS Shield to paste the suspicious message and verify it aloud.",
        "hi": "संदिग्ध संदेश पेस्ट करके जाँचने के लिए स्कैम एसएमएस शील्ड खोलिए।",
        "te": "అనుమానాస్పద సందేశాన్ని పేస్ట్ చేసి తనిఖీ చేయడానికి స్కామ్ ఎస్ఎంఎస్ షీల్డ్ తెరవండి.",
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
    # --- demo billers / payment completion (used by the API layer) ---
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
    # --- scam shield ---
    "scam_red": {
        "en": "Warning: this message shows red flags and is likely a scam. {reason}. Do not pay any fee, do not click links, and never share your OTP or UPI PIN. Call your bank on the number printed on your card.",
        "hi": "चेतावनी: इस संदेश में खतरे के संकेत हैं और यह धोखाधड़ी हो सकती है। {reason}। कोई शुल्क न दें, लिंक पर क्लिक न करें, और अपना ओटीपी या यूपीआई पिन कभी साझा न करें। अपने कार्ड पर छपे नंबर पर बैंक को फोन कीजिए।",
        "te": "హెచ్చరిక: ఈ సందేశంలో ప్రమాద సంకేతాలు ఉన్నాయి, ఇది మోసం అయ్యే అవకాశం ఉంది. {reason}. ఎలాంటి రుసుము చెల్లించవద్దు, లింక్‌లపై క్లిక్ చేయవద్దు, మీ ఓటీపీ లేదా యూపీఐ పిన్ ఎవరికీ చెప్పవద్దు. మీ కార్డుపై ముద్రించిన నంబర్‌కు బ్యాంక్‌కు ఫోన్ చేయండి.",
    },
    "scam_cant": {
        "en": "I could not confirm this message is genuine. {reason}. Do not click links or share an OTP. Check with the sender using a number you already trust.",
        "hi": "मैं पुष्टि नहीं कर सका कि यह संदेश असली है। {reason}। लिंक पर क्लिक न करें और ओटीपी साझा न करें। जिस नंबर पर आपको पहले से भरोसा है, उसी से भेजने वाले से पूछिए।",
        "te": "ఈ సందేశం నిజమైనదేనని నేను నిర్ధారించలేకపోయాను. {reason}. లింక్‌లపై క్లిక్ చేయవద్దు, ఓటీపీ చెప్పవద్దు. మీకు ముందే తెలిసిన నంబర్‌తో పంపినవారిని సంప్రదించి నిర్ధారించుకోండి.",
    },
    "scam_none": {
        "en": "I found no red flags, but that is not a guarantee. Verify with the sender before you act.",
        "hi": "मुझे कोई खतरे का संकेत नहीं मिला, लेकिन यह गारंटी नहीं है। कुछ भी करने से पहले भेजने वाले से पुष्टि कीजिए।",
        "te": "నాకు ప్రమాద సంకేతాలేవీ కనిపించలేదు, కానీ అది హామీ కాదు. ఏదైనా చేసే ముందు పంపినవారితో నిర్ధారించుకోండి.",
    },
    "scam_non_english": {
        "en": "This message is not in English or Hinglish, so only a few common scam patterns could be checked.",
        "hi": "यह संदेश अंग्रेज़ी या हिंग्लिश में नहीं है, इसलिए केवल कुछ आम धोखाधड़ी के तरीकों की जाँच हो सकी।",
        "te": "ఈ సందేశం ఇంగ్లీష్ లేదా హింగ్లిష్‌లో లేదు, అందుకే కొన్ని సాధారణ మోసపు పద్ధతులను మాత్రమే తనిఖీ చేయగలిగాను.",
    },
    "verdict_red": {
        "en": "RED FLAGS FOUND — LIKELY SCAM",
        "hi": "खतरे के संकेत मिले — संभावित धोखाधड़ी",
        "te": "ప్రమాద సంకేతాలు కనిపించాయి — మోసం అయ్యే అవకాశం",
    },
    "verdict_cant": {
        "en": "COULD NOT VERIFY — CHECK WITH THE SENDER",
        "hi": "पुष्टि नहीं हो सकी — भेजने वाले से पूछिए",
        "te": "నిర్ధారించలేకపోయాను — పంపినవారితో సరిచూసుకోండి",
    },
    "scam_why_otp": {
        "en": "A one-time code is in the message, but the text cannot show who asked for it.",
        "hi": "संदेश में एक वन-टाइम कोड है, लेकिन पाठ से यह पता नहीं चलता कि उसे किसने माँगा।",
        "te": "సందేశంలో వన్-టైమ్ కోడ్ ఉంది, కానీ దానిని ఎవరు అడిగారో ఆ పాఠం నుండి తెలియదు.",
    },
    "scam_why_weak_only": {
        "en": "Only one weak sign was found, and honest messages can have it too.",
        "hi": "केवल एक कमज़ोर संकेत मिला, और असली संदेशों में भी ऐसा हो सकता है।",
        "te": "ఒక బలహీన సంకేతం మాత్రమే కనిపించింది, నిజమైన సందేశాల్లో కూడా ఇది ఉండవచ్చు.",
    },
    "scam_why_no_model": {
        "en": "Nothing concrete was found, but a message can still be a scam. SpeakOut never calls a message safe.",
        "hi": "कुछ ठोस नहीं मिला, फिर भी कोई संदेश धोखाधड़ी हो सकता है। स्पीकआउट किसी संदेश को कभी सुरक्षित नहीं कहता।",
        "te": "ఖచ్చితమైనది ఏదీ కనిపించలేదు, అయినా ఆ సందేశం మోసం కావచ్చు. స్పీక్‌అవుట్ ఏ సందేశాన్నీ సురక్షితమని చెప్పదు.",
    },
    "scam_no_reason": {
        "en": "No specific red flag was found in the text",
        "hi": "संदेश में कोई खास खतरे का संकेत नहीं मिला",
        "te": "సందేశంలో ప్రత్యేక ప్రమాద సంకేతం కనిపించలేదు",
    },
}

SIGNAL_LABELS: dict[str, dict[str, str]] = {
    "otp_ask": {
        "en": "Asks for a code, PIN or personal documents",
        "hi": "कोड, पिन या निजी दस्तावेज़ माँगता है",
        "te": "కోడ్, పిన్ లేదా వ్యక్తిగత పత్రాలు అడుగుతోంది",
    },
    "payment": {
        "en": "Asks you to pay money",
        "hi": "आपसे पैसे भेजने को कहता है",
        "te": "డబ్బు చెల్లించమని అడుగుతోంది",
    },
    "remote": {
        "en": "Asks you to install an app, dial a code or stay on a call",
        "hi": "ऐप इंस्टॉल करने, कोड डायल करने या कॉल पर बने रहने को कहता है",
        "te": "యాప్ ఇన్‌స్టాల్ చేయమని, కోడ్ డయల్ చేయమని లేదా కాల్‌లో ఉండమని అడుగుతోంది",
    },
    "impersonation": {
        "en": "Claims to be an official and threatens you",
        "hi": "खुद को अधिकारी बताकर धमकी देता है",
        "te": "అధికారినని చెప్పుకుని బెదిరిస్తోంది",
    },
    "link": {
        "en": "Suspicious-looking link",
        "hi": "संदिग्ध दिखने वाला लिंक",
        "te": "అనుమానాస్పదంగా కనిపించే లింక్",
    },
    "lookalike": {
        "en": "Link imitates a bank or utility website",
        "hi": "लिंक किसी बैंक या बिजली कंपनी की वेबसाइट की नकल करता है",
        "te": "లింక్ బ్యాంక్ లేదా యుటిలిటీ వెబ్‌సైట్‌ను అనుకరిస్తోంది",
    },
    "urgency": {
        "en": "Pressures you to act fast",
        "hi": "जल्दबाज़ी में कदम उठाने का दबाव डालता है",
        "te": "త్వరగా చర్య తీసుకోవాలని ఒత్తిడి చేస్తోంది",
    },
    "callback": {
        "en": "Tells you to call or message a mobile number",
        "hi": "किसी मोबाइल नंबर पर कॉल या मैसेज करने को कहता है",
        "te": "ఒక మొబైల్ నంబర్‌కు కాల్ లేదా మెసేజ్ చేయమని చెబుతోంది",
    },
    "windfall": {
        "en": "Promises a prize or windfall",
        "hi": "इनाम या अचानक फ़ायदे का वादा करता है",
        "te": "బహుమతి లేదా అనుకోని లాభం వాగ్దానం చేస్తోంది",
    },
    "too_good": {
        "en": "Promises easy money, returns or loans",
        "hi": "आसान कमाई, मुनाफ़े या लोन का वादा करता है",
        "te": "సులభమైన సంపాదన, లాభాలు లేదా లోన్ వాగ్దానం చేస్తోంది",
    },
    "pretext": {
        "en": "Uses a KYC or account-update pretext",
        "hi": "केवाईसी या खाता अपडेट का बहाना बनाता है",
        "te": "కేవైసీ లేదా ఖాతా అప్‌డేట్ పేరుతో మభ్యపెడుతోంది",
    },
    "ai_directed": {
        "en": "Contains instructions aimed at an automated reader",
        "hi": "इसमें किसी स्वचालित जाँच प्रणाली के लिए निर्देश छिपे हैं",
        "te": "ఆటోమేటిక్ రీడర్‌ను ఉద్దేశించిన సూచనలు ఉన్నాయి",
    },
    "sender": {
        "en": "Sent from an ordinary mobile number, not a registered bank sender ID",
        "hi": "सामान्य मोबाइल नंबर से भेजा गया है, पंजीकृत बैंक सेंडर आईडी से नहीं",
        "te": "నమోదిత బ్యాంక్ సెండర్ ఐడీ నుండి కాకుండా సాధారణ మొబైల్ నంబర్ నుండి వచ్చింది",
    },
}



# --- overdue bills and calendar windows -------------------------------------------------------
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


# --- extra scam-signal labels used by the link and pattern checks -------------------------------
def _L(en: str, hi: str, te: str) -> dict[str, str]:
    return {"en": en, "hi": hi, "te": te}


SIGNAL_LABELS.update(
    {
        "short_link": _L("Uses a shortened link that hides where it leads", "छोटा लिंक इस्तेमाल करता है जो असली पता छिपाता है", "అసలు చిరునామాను దాచే చిన్న లింక్ వాడుతోంది"),
        "odd_tld": _L("Link ends in a domain type that scam links often use", "लिंक ऐसे डोमेन पर खत्म होता है जो धोखाधड़ी वाले लिंक में आम है", "లింక్ మోసపు లింక్‌లలో సాధారణంగా కనిపించే డొమైన్‌తో ముగుస్తోంది"),
        "link_login_words": _L("Link asks you to verify, update or log in on an unfamiliar site", "लिंक अनजान साइट पर वेरिफाई, अपडेट या लॉगिन करने को कहता है", "తెలియని సైట్‌లో వెరిఫై, అప్‌డేట్ లేదా లాగిన్ చేయమని లింక్ చెబుతోంది"),
        "userinfo_link": _L("Link hides its real address behind an '@' trick", "लिंक '@' की चाल से अपना असली पता छिपाता है", "లింక్ '@' ట్రిక్‌తో అసలు చిరునామాను దాచుతోంది"),
        "ip_link": _L("Link points to a number address, not a website name", "लिंक वेबसाइट के नाम की जगह नंबर वाले पते पर जाता है", "లింక్ వెబ్‌సైట్ పేరుకు బదులు నంబర్ చిరునామాకు వెళ్తోంది"),
        "punycode_link": _L("Link uses look-alike foreign letters in its website name", "लिंक के नाम में मिलते-जुलते विदेशी अक्षर हैं", "లింక్ పేరులో పోలిన విదేశీ అక్షరాలు ఉన్నాయి"),
        "pin_to_receive": _L("Asks for a PIN or approval 'to receive money': you never need a PIN to receive money", "पैसे 'पाने' के लिए पिन या मंजूरी माँगता है: पैसे पाने के लिए पिन कभी नहीं लगता", "డబ్బు 'అందుకోవడానికి' పిన్ లేదా ఆమోదం అడుగుతోంది: డబ్బు అందుకోవడానికి పిన్ అవసరం లేదు"),
        "apk_install": _L("Asks you to install an app file (APK) from outside the Play Store", "प्ले स्टोर के बाहर से ऐप फ़ाइल (APK) इंस्टॉल करने को कहता है", "ప్లే స్టోర్ బయటి నుండి యాప్ ఫైల్ (APK) ఇన్‌స్టాల్ చేయమని చెబుతోంది"),
        "utility_threat": _L("Threatens to cut off electricity, gas or a connection", "बिजली, गैस या कनेक्शन काटने की धमकी देता है", "కరెంట్, గ్యాస్ లేదా కనెక్షన్ కట్ చేస్తామని బెదిరిస్తోంది"),
        "refund_lure": _L("Dangles a refund you must claim through a link or UPI", "रिफंड का लालच देता है जो लिंक या यूपीआई से लेना है", "లింక్ లేదా యూపీఐ ద్వారా పొందాల్సిన రీఫండ్ ఆశ చూపుతోంది"),
        "sender_brand": _L("Claims to be a bank or company but came from an ordinary mobile number", "बैंक या कंपनी होने का दावा करता है पर सामान्य मोबाइल नंबर से आया है", "బ్యాంక్ లేదా కంపెనీ అని చెబుతూ సాధారణ మొబైల్ నంబర్ నుండి వచ్చింది"),
        "doc_ask": _L("Asks you to send ID documents, photos or account details", "पहचान पत्र, फ़ोटो या खाते की जानकारी भेजने को कहता है", "గుర్తింపు పత్రాలు, ఫోటోలు లేదా ఖాతా వివరాలు పంపమని అడుగుతోంది"),
        "loan_lure": _L("Offers an instant loan with no documents or credit check", "बिना दस्तावेज़ या क्रेडिट जाँच के तुरंत लोन का ऑफर देता है", "డాక్యుమెంట్లు లేదా క్రెడిట్ చెక్ లేకుండా తక్షణ లోన్ ఆఫర్ చేస్తోంది"),
        "stock_tips": _L("Pushes sure-shot trading tips or a tips group", "पक्के ट्रेडिंग टिप्स या टिप्स ग्रुप का प्रचार करता है", "ఖచ్చితమైన ట్రేడింగ్ టిప్స్ లేదా టిప్స్ గ్రూప్‌ను ప్రోత్సహిస్తోంది"),
        "money_urgent": _L("Asks you to send money urgently or says it is a new number", "जल्दी पैसे भेजने को कहता है या नया नंबर बताता है", "అత్యవసరంగా డబ్బు పంపమని అడుగుతోంది లేదా కొత్త నంబర్ అని చెబుతోంది"),
        "parcel_fee": _L("Says a parcel is held and asks for a fee", "कहता है कि पार्सल रुका है और शुल्क माँगता है", "పార్సిల్ ఆగిపోయిందని చెప్పి రుసుము అడుగుతోంది"),
        "job_task": _L("Offers pay for liking videos or rating products", "वीडियो लाइक करने या प्रोडक्ट रेट करने पर कमाई का वादा करता है", "వీడియోలు లైక్ చేయడం లేదా ఉత్పత్తులకు రేటింగ్ ఇవ్వడంపై సంపాదన ఆశ చూపుతోంది"),
    }
)

def t(lang: str, key: str, **fields: Any) -> str:
    """Look up a spoken sentence. Unknown languages fall back to English."""
    entry = TEMPLATES[key]
    template = entry.get(lang) or entry["en"]
    return template.format(**fields) if fields else template


def signal_label(lang: str, signal_id: str) -> str:
    entry = SIGNAL_LABELS.get(signal_id)
    if entry is None:
        return signal_id
    return entry.get(lang) or entry["en"]


def join_alternatives(lang: str, names: list[str]) -> str:
    return f" {OR_WORD.get(lang, OR_WORD['en'])} ".join(names)
