"""Reply templates for the core voice flow (English, Hindi, Telugu).

Missing keys or languages fall back to English, and the TTS layer chooses the
voice from the script of the final text, so a fallback is always read by an
English voice rather than an English sentence being mangled by a Telugu voice.

NOTE: the Hindi and Telugu strings are written to be short and plain, but they
have not been reviewed by a native speaker.  Have one proofread them before a
public launch.
"""

from __future__ import annotations

MESSAGES: dict[str, dict[str, str]] = {
    "emi_card_tenure": {
        "en": "Your {item} EMI on {biller} has {months} months left at {amt} per month. It is billed inside your card statement due on {date}.",
        "hi": "आपकी {biller} पर {item} की ईएमआई में {months} महीने बाकी हैं, हर महीने {amt}। यह आपके कार्ड स्टेटमेंट में जुड़ती है, जिसकी आखिरी तारीख {date} है।",
        "te": "మీ {biller} లో {item} ఈఎంఐకి {months} నెలలు మిగిలి ఉన్నాయి, ప్రతి నెల {amt}. ఇది మీ కార్డ్ స్టేట్‌మెంట్‌లో చేరుతుంది, చివరి తేదీ {date}.",
    },
    "emi_card_no_tenure": {
        "en": "Your {item} EMI on {biller} is {amt} per month, due on {date}. Remaining tenure months are not listed in this statement.",
        "hi": "आपकी {biller} पर {item} की ईएमआई हर महीने {amt} है, आखिरी तारीख {date}। इस स्टेटमेंट में बाकी महीने नहीं दिए गए हैं।",
        "te": "మీ {biller} లో {item} ఈఎంఐ ప్రతి నెల {amt}, చివరి తేదీ {date}. ఈ స్టేట్‌మెంట్‌లో మిగిలిన నెలల వివరాలు లేవు.",
    },
    "emi_loan": {
        "en": "Your {item} with {lender} has {months} months left at {amt} per month. Next instalment is due on {date}.",
        "hi": "{lender} के साथ आपके {item} में {months} महीने बाकी हैं, हर महीने {amt}। अगली किस्त की तारीख {date} है।",
        "te": "{lender} తో మీ {item} కు {months} నెలలు మిగిలి ఉన్నాయి, ప్రతి నెల {amt}. తదుపరి వాయిదా తేదీ {date}.",
    },
    "emi_not_found": {
        "en": "I could not find a matching EMI in your ledger.",
        "hi": "आपके खाते में मुझे कोई मिलती-जुलती ईएमआई नहीं मिली।",
        "te": "మీ లెడ్జర్‌లో సరిపోయే ఈఎంఐ కనబడలేదు.",
    },
    "disambig_prompt": {
        "en": "You have {n} matching EMIs: {names}. Which one do you mean?",
        "hi": "आपकी {n} ईएमआई मिलती हैं: {names}। आप कौन सी पूछ रहे हैं?",
        "te": "మీకు {n} ఈఎంఐలు ఉన్నాయి: {names}. ఏది అడుగుతున్నారు?",
    },
    "disambig_reprompt": {
        "en": "I still need to know which one: {names}. Say the item name or say first or second.",
        "hi": "मुझे अब भी जानना है कि कौन सी: {names}। चीज़ का नाम बोलें, या पहली या दूसरी कहें।",
        "te": "ఏదో నాకు ఇంకా తెలియాలి: {names}. వస్తువు పేరు చెప్పండి, లేదా మొదటిది లేదా రెండవది అనండి.",
    },
    "bills_none": {
        "en": "You have no unpaid bills due in that period.",
        "hi": "उस अवधि में आपका कोई बिल बाकी नहीं है।",
        "te": "ఆ కాలంలో చెల్లించాల్సిన బిల్లులు ఏవీ లేవు.",
    },
    "bills_none_overdue": {
        "en": "You have no overdue bills.",
        "hi": "आपका कोई बिल देर से नहीं है।",
        "te": "మీకు ఆలస్యమైన బిల్లులు ఏవీ లేవు.",
    },
    "bills_none_but_overdue": {
        "en": "Nothing else is due in that period, but these are overdue: {parts}. Say which bill name you want to pay.",
        "hi": "उस अवधि में और कुछ बाकी नहीं है, लेकिन ये बिल देर से हैं: {parts}। जो बिल भरना है उसका नाम बोलें।",
        "te": "ఆ కాలంలో ఇంకేమీ లేదు, కానీ ఈ బిల్లులు ఆలస్యమయ్యాయి: {parts}. ఏ బిల్లు చెల్లించాలో పేరు చెప్పండి.",
    },
    "bills_single": {
        "en": "Your {biller} ending {last4} has a total due of {amt}, due on {date}. Say 'Pay it' to start payment or 'Ask my son' to share.",
        "hi": "आपके {biller} (अंतिम अंक {last4}) का कुल बकाया {amt} है, आखिरी तारीख {date}। भुगतान के लिए 'Pay it' बोलें, या परिवार को भेजने के लिए 'Ask my son' बोलें।",
        "te": "మీ {biller} ({last4}) మొత్తం బకాయి {amt}, చివరి తేదీ {date}. చెల్లింపు కోసం 'Pay it' అనండి, లేదా కుటుంబానికి పంపడానికి 'Ask my son' అనండి.",
    },
    "bills_single_overdue": {
        "en": "Your {biller} ending {last4} is overdue by {days} days. Total due is {amt}, it was due on {date}. Say 'Pay it' to start payment or 'Ask my son' to share.",
        "hi": "आपका {biller} (अंतिम अंक {last4}) {days} दिन से देर पर है। कुल बकाया {amt} है, आखिरी तारीख {date} थी। भुगतान के लिए 'Pay it' बोलें, या 'Ask my son' बोलें।",
        "te": "మీ {biller} ({last4}) {days} రోజులు ఆలస్యమైంది. మొత్తం బకాయి {amt}, చివరి తేదీ {date}. చెల్లింపు కోసం 'Pay it' అనండి, లేదా 'Ask my son' అనండి.",
    },
    "bill_part": {
        "en": "{biller} for {amt} due {date}",
        "hi": "{biller}, {amt}, तारीख {date}",
        "te": "{biller}, {amt}, తేదీ {date}",
    },
    "bill_part_overdue": {
        "en": "{biller} for {amt}, {days} days overdue",
        "hi": "{biller}, {amt}, {days} दिन देर",
        "te": "{biller}, {amt}, {days} రోజులు ఆలస్యం",
    },
    "bills_multi": {
        "en": "You have {n} bills due: {parts}. Say which bill name you want to pay.",
        "hi": "आपके {n} बिल बाकी हैं: {parts}। जो बिल भरना है उसका नाम बोलें।",
        "te": "మీకు {n} బిల్లులు ఉన్నాయి: {parts}. ఏ బిల్లు చెల్లించాలో పేరు చెప్పండి.",
    },
    "window_past": {
        "en": "I can only check bills that are due now or coming up, not past dates.",
        "hi": "मैं अभी या आने वाली तारीखों के बिल देख सकता हूँ, पिछली तारीखों के नहीं।",
        "te": "నేను ఇప్పుడు లేదా రాబోయే తేదీల బిల్లులను మాత్రమే చూడగలను, గతంలోని వాటిని కాదు.",
    },
    "bill_paid": {
        "en": "Your {biller} ending {last4} is already marked as paid for this cycle.",
        "hi": "आपका {biller} (अंतिम अंक {last4}) इस चक्र के लिए पहले से चुका हुआ दर्ज है।",
        "te": "మీ {biller} ({last4}) ఈ చక్రానికి ఇప్పటికే చెల్లించినట్టు నమోదైంది.",
    },
    "pay_which": {
        "en": "Which bill would you like to pay? Please say the biller or item name like HDFC, SBI, BESCOM, TV, Fridge, or Bajaj.",
        "hi": "कौन सा बिल भरना है? बिलर या चीज़ का नाम बोलें, जैसे HDFC, SBI, BESCOM, टीवी, फ्रिज या बजाज।",
        "te": "ఏ బిల్లు చెల్లించాలి? HDFC, SBI, BESCOM, టీవీ, ఫ్రిజ్ లేదా బజాజ్ వంటి పేరు చెప్పండి.",
    },
    "pay_amount_card": {
        "en": "For {biller} ending {last4}, do you want to pay the Total Due of {tot} or Minimum Due of {mn}? Say 'Total' or 'Minimum'.",
        "hi": "{biller} (अंतिम अंक {last4}) के लिए कुल बकाया {tot} भरना है या न्यूनतम बकाया {mn}? 'Total' या 'Minimum' बोलें।",
        "te": "{biller} ({last4}) కోసం మొత్తం బకాయి {tot} చెల్లించాలా లేక కనీస బకాయి {mn} చెల్లించాలా? 'Total' లేదా 'Minimum' అనండి.",
    },
    "pay_amount_emi": {
        "en": "{item} is a card EMI billed inside your {biller} statement, not a separate payment. Do you want to pay the Total Due of {tot} or Minimum Due of {mn}? Say 'Total' or 'Minimum'.",
        "hi": "{item} एक कार्ड ईएमआई है जो आपके {biller} स्टेटमेंट में जुड़ती है, अलग भुगतान नहीं है। कुल बकाया {tot} भरना है या न्यूनतम {mn}? 'Total' या 'Minimum' बोलें।",
        "te": "{item} ఒక కార్డ్ ఈఎంఐ, ఇది మీ {biller} స్టేట్‌మెంట్‌లో చేరుతుంది, వేరే చెల్లింపు కాదు. మొత్తం బకాయి {tot} చెల్లించాలా లేక కనీస బకాయి {mn} చెల్లించాలా? 'Total' లేదా 'Minimum' అనండి.",
    },
    "confirm_prompt": {
        "en": "Please confirm: {kind} payment of {amt} to {biller} due on {date}. Say 'Confirm pay', tap Confirm Payment, say 'Ask my son', or say 'Cancel'.",
        "hi": "कृपया पुष्टि करें: {biller} को {amt} का {kind} भुगतान, आखिरी तारीख {date}। 'Confirm pay' बोलें, Confirm Payment बटन दबाएं, 'Ask my son' बोलें, या 'Cancel' बोलें।",
        "te": "దయచేసి నిర్ధారించండి: {biller} కు {amt} {kind} చెల్లింపు, చివరి తేదీ {date}. 'Confirm pay' అనండి, Confirm Payment బటన్ నొక్కండి, 'Ask my son' అనండి, లేదా 'Cancel' అనండి.",
    },
    "confirm_done": {
        "en": "Confirmed. Payment QR and UPI handoff ready for {biller}, {amt}. Scan the QR code with your UPI app or tap Open UPI App on mobile.",
        "hi": "पुष्टि हो गई। {biller}, {amt} के लिए यूपीआई भुगतान तैयार है। अपने यूपीआई ऐप से क्यूआर कोड स्कैन करें या मोबाइल पर Open UPI App दबाएं।",
        "te": "నిర్ధారణ అయింది. {biller}, {amt} కోసం యూపీఐ చెల్లింపు సిద్ధంగా ఉంది. మీ యూపీఐ యాప్‌తో క్యూఆర్ కోడ్ స్కాన్ చేయండి లేదా మొబైల్‌లో Open UPI App నొక్కండి.",
    },
    "confirm_none": {
        "en": "There is no payment waiting for confirmation. Ask about a bill and say Pay first.",
        "hi": "पुष्टि के लिए कोई भुगतान इंतज़ार में नहीं है। पहले किसी बिल के बारे में पूछें और Pay बोलें।",
        "te": "నిర్ధారణ కోసం ఎదురుచూస్తున్న చెల్లింపు ఏదీ లేదు. ముందు ఒక బిల్లు గురించి అడిగి Pay అనండి.",
    },
    "confirm_invalid": {
        "en": "I did not hear an exact confirmation. Please say 'Confirm pay' or tap the Confirm Payment button, or say 'Cancel'.",
        "hi": "मैंने सही पुष्टि नहीं सुनी। कृपया 'Confirm pay' बोलें, या Confirm Payment बटन दबाएं, या 'Cancel' बोलें।",
        "te": "సరైన నిర్ధారణ వినిపించలేదు. దయచేసి 'Confirm pay' అనండి, లేదా Confirm Payment బటన్ నొక్కండి, లేదా 'Cancel' అనండి.",
    },
    "cancelled": {
        "en": "Cancelled. You are back on the main screen.",
        "hi": "रद्द कर दिया। आप मुख्य स्क्रीन पर वापस हैं।",
        "te": "రద్దు చేశాను. మీరు ప్రధాన స్క్రీన్‌కు తిరిగి వచ్చారు.",
    },
    "unknown_biller": {
        "en": "I could not find any bill or EMI for {name} in your ledger.",
        "hi": "आपके खाते में {name} का कोई बिल या ईएमआई नहीं मिला।",
        "te": "మీ లెడ్జర్‌లో {name} కు సంబంధించిన బిల్లు లేదా ఈఎంఐ కనబడలేదు.",
    },
    "no_intent": {
        "en": "I did not catch a bill or EMI question. Please tap and ask about your bills, EMIs, or statements.",
        "hi": "मुझे बिल या ईएमआई का सवाल समझ नहीं आया। कृपया दबाकर अपने बिल, ईएमआई या स्टेटमेंट के बारे में पूछें।",
        "te": "మీ బిల్లు లేదా ఈఎంఐ ప్రశ్న అర్థం కాలేదు. దయచేసి నొక్కి మీ బిల్లులు, ఈఎంఐలు లేదా స్టేట్‌మెంట్ల గురించి అడగండి.",
    },
    "no_intent_cards": {
        "en": "I did not catch a bill or EMI question. Tap one of your bills on the screen or ask again.",
        "hi": "मुझे बिल या ईएमआई का सवाल समझ नहीं आया। स्क्रीन पर कोई बिल दबाएं या फिर पूछें।",
        "te": "మీ బిల్లు లేదా ఈఎంఐ ప్రశ్న అర్థం కాలేదు. స్క్రీన్‌పై ఒక బిల్లును నొక్కండి లేదా మళ్లీ అడగండి.",
    },
}

AMOUNT_KIND: dict[str, dict[str, str]] = {
    "total": {"en": "total", "hi": "कुल", "te": "మొత్తం"},
    "minimum": {"en": "minimum", "hi": "न्यूनतम", "te": "కనీస"},
    "emi instalment": {"en": "EMI instalment", "hi": "किस्त", "te": "వాయిదా"},
}


def tr(key: str, lang: str, **kwargs: object) -> str:
    """Render template ``key`` in ``lang`` (English fallback)."""

    table = MESSAGES[key]
    template = table.get(lang) or table["en"]
    return template.format(**kwargs)


def amount_kind(kind: str, lang: str) -> str:
    row = AMOUNT_KIND.get(kind.lower().replace("_", " "))
    if not row:
        return kind.lower().replace("_", " ")
    return row.get(lang) or row["en"]
