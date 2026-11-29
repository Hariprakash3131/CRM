"""Fixed bot texts (en / ta / hi). Conversational replies come from ai_engine.chat_reply; these
are the parts that must not go through the AI: the consent notice, contact details (the fairness
filter removes email and phone before any prompt), menus and data from our own tables."""

from __future__ import annotations

LANGUAGES = ("en", "ta", "hi")

TEXTS: dict[str, dict[str, str]] = {
    "consent": {
        "en": (
            "Hello! I am the hiring assistant of {company}. We use the details you share here "
            "only for hiring; you can ask us to delete them at any time. Reply YES to continue. "
            "(Type Tamil or Hindi to change the language.)"
        ),
        "ta": (
            "வணக்கம்! நான் {company} நிறுவனத்தின் பணியமர்த்தல் உதவியாளர். நீங்கள் பகிரும் விவரங்கள் "
            "பணியமர்த்தலுக்கு மட்டுமே பயன்படுத்தப்படும்; எப்போது வேண்டுமானாலும் நீக்கச் சொல்லலாம். "
            "தொடர YES என்று பதிலளிக்கவும்."
        ),
        "hi": (
            "नमस्ते! मैं {company} का भर्ती सहायक हूँ। आपकी दी गई जानकारी केवल भर्ती के लिए "
            "उपयोग होगी; आप कभी भी इसे हटाने के लिए कह सकते हैं। आगे बढ़ने के लिए YES लिखें।"
        ),
    },
    "consent_needed": {
        "en": "Please reply YES to agree before we continue.",
        "ta": "தொடர்வதற்கு முன் ஒப்புக்கொள்ள YES என்று பதிலளிக்கவும்.",
        "hi": "आगे बढ़ने से पहले सहमति के लिए YES लिखें।",
    },
    "ask_name": {
        "en": "Thank you. What is your full name?",
        "ta": "நன்றி. உங்கள் முழுப் பெயர் என்ன?",
        "hi": "धन्यवाद। आपका पूरा नाम क्या है?",
    },
    "ask_email": {
        "en": "What is your email address?",
        "ta": "உங்கள் மின்னஞ்சல் முகவரி என்ன?",
        "hi": "आपका ईमेल पता क्या है?",
    },
    "bad_email": {
        "en": "That does not look like an email address. Please type it again.",
        "ta": "இது சரியான மின்னஞ்சல் போலத் தெரியவில்லை. மீண்டும் தட்டச்சு செய்யவும்.",
        "hi": "यह सही ईमेल नहीं लगता। कृपया फिर से लिखें।",
    },
    "ask_phone": {
        "en": "What is your mobile number?",
        "ta": "உங்கள் மொபைல் எண் என்ன?",
        "hi": "आपका मोबाइल नंबर क्या है?",
    },
    "bad_phone": {
        "en": "Please send a 10-digit mobile number.",
        "ta": "10 இலக்க மொபைல் எண்ணை அனுப்பவும்.",
        "hi": "कृपया 10 अंकों का मोबाइल नंबर भेजें।",
    },
    "language_set": {
        "en": "Okay, we will continue in English.",
        "ta": "சரி, இனி தமிழில் தொடர்வோம்.",
        "hi": "ठीक है, अब हम हिंदी में बात करेंगे।",
    },
    "choose_job": {
        "en": "These roles are open. Reply with the number of the role you want:",
        "ta": "இந்தப் பணிகள் திறந்துள்ளன. நீங்கள் விரும்பும் பணியின் எண்ணை அனுப்பவும்:",
        "hi": "ये पद खुले हैं। जिस पद में रुचि है उसका नंबर भेजें:",
    },
    "no_jobs": {
        "en": "There are no open roles right now. A recruiter will contact you.",
        "ta": "தற்போது திறந்த பணியிடங்கள் இல்லை. ஒரு recruiter உங்களைத் தொடர்பு கொள்வார்.",
        "hi": "अभी कोई पद खुला नहीं है। एक रिक्रूटर आपसे संपर्क करेंगे।",
    },
    "ask_cv": {
        "en": "Please upload your CV (PDF or Word).",
        "ta": "உங்கள் CV-ஐ (PDF அல்லது Word) பதிவேற்றவும்.",
        "hi": "कृपया अपना CV (PDF या Word) अपलोड करें।",
    },
    "bad_cv": {
        "en": "I could not use that file: {error} Please send a PDF or Word CV.",
        "ta": "அந்தக் கோப்பைப் பயன்படுத்த முடியவில்லை: {error} PDF அல்லது Word CV அனுப்பவும்.",
        "hi": "वह फ़ाइल उपयोग नहीं हो सकी: {error} कृपया PDF या Word CV भेजें।",
    },
    "applied": {
        "en": "Thank you! Your application for {job} is submitted (reference {reference}). "
        "We will email you the result of the screening.",
        "ta": "நன்றி! {job} பணிக்கான உங்கள் விண்ணப்பம் சமர்ப்பிக்கப்பட்டது (எண் {reference}). "
        "தேர்வு முடிவை மின்னஞ்சலில் அனுப்புவோம்.",
        "hi": "धन्यवाद! {job} के लिए आपका आवेदन जमा हो गया है (संदर्भ {reference})। "
        "स्क्रीनिंग का परिणाम हम ईमेल पर भेजेंगे।",
    },
    "already_applied": {
        "en": "You have already applied for {job}. Ask me for your status at any time.",
        "ta": "{job} பணிக்கு நீங்கள் ஏற்கனவே விண்ணப்பித்துள்ளீர்கள். நிலையை எப்போது வேண்டுமானாலும் கேளுங்கள்.",
        "hi": "आप {job} के लिए पहले ही आवेदन कर चुके हैं। अपनी स्थिति कभी भी पूछें।",
    },
    "status_line": {
        "en": "{job}: {status}",
        "ta": "{job}: {status}",
        "hi": "{job}: {status}",
    },
    "status_intro": {
        "en": "Here is your application status:",
        "ta": "உங்கள் விண்ணப்ப நிலை:",
        "hi": "आपके आवेदन की स्थिति:",
    },
    "status_none": {
        "en": "I could not find an application from you yet.",
        "ta": "உங்கள் விண்ணப்பம் எதுவும் இன்னும் கிடைக்கவில்லை.",
        "hi": "आपका कोई आवेदन अभी नहीं मिला।",
    },
    "login_needed": {
        "en": "To protect your data, please sign in to the candidate portal to see your status "
        "or book slots.",
        "ta": "உங்கள் தரவைப் பாதுகாக்க, நிலையைப் பார்க்க அல்லது நேரம் பதிவு செய்ய candidate "
        "portal-இல் உள்நுழையவும்.",
        "hi": "आपके डेटा की सुरक्षा के लिए, स्थिति देखने या स्लॉट बुक करने हेतु कैंडिडेट पोर्टल में " "साइन इन करें।",
    },
    "slots_intro": {
        "en": "These interview slots are free. Reply with a number:",
        "ta": "இந்த நேர்காணல் நேரங்கள் காலியாக உள்ளன. ஒரு எண்ணை அனுப்பவும்:",
        "hi": "ये इंटरव्यू स्लॉट खाली हैं। एक नंबर भेजें:",
    },
    "no_interview": {
        "en": "You have no interview waiting for a slot right now.",
        "ta": "தற்போது நேரம் பதிவு செய்ய வேண்டிய நேர்காணல் எதுவும் இல்லை.",
        "hi": "अभी स्लॉट चुनने के लिए कोई इंटरव्यू नहीं है।",
    },
    "no_slots": {
        "en": "No free slots right now. A recruiter will share new times with you.",
        "ta": "தற்போது காலி நேரங்கள் இல்லை. புதிய நேரங்களை recruiter பகிர்வார்.",
        "hi": "अभी कोई स्लॉट खाली नहीं है। रिक्रूटर नए समय बताएंगे।",
    },
    "booked": {
        "en": "Booked: {when}. You will get the invitation by email.",
        "ta": "பதிவு செய்யப்பட்டது: {when}. அழைப்பு மின்னஞ்சலில் வரும்.",
        "hi": "बुक हो गया: {when}। आमंत्रण ईमेल पर मिलेगा।",
    },
    "slot_taken": {
        "en": "Sorry, that slot was just taken. Here are the free ones again:",
        "ta": "மன்னிக்கவும், அந்த நேரம் பதிவாகிவிட்டது. காலி நேரங்கள்:",
        "hi": "माफ़ कीजिए, वह स्लॉट अभी बुक हो गया। खाली स्लॉट:",
    },
    "pick_number": {
        "en": "Please reply with one of the numbers above.",
        "ta": "மேலே உள்ள எண்களில் ஒன்றை அனுப்பவும்.",
        "hi": "कृपया ऊपर दिए नंबरों में से एक भेजें।",
    },
    "anything_else": {
        "en": "Your application is in. Ask me for your status or to book an interview slot.",
        "ta": "உங்கள் விண்ணப்பம் பெறப்பட்டது. நிலையை அறிய அல்லது நேர்காணல் நேரம் பதிவு செய்ய என்னிடம் கேளுங்கள்.",
        "hi": "आपका आवेदन मिल गया है। स्थिति जानने या इंटरव्यू स्लॉट बुक करने के लिए मुझसे पूछें।",
    },
    "handover": {
        "en": "I will ask a recruiter to help you with this. They will reply here.",
        "ta": "இதற்கு ஒரு recruiter உதவுவார். அவர் இங்கே பதிலளிப்பார்.",
        "hi": "इसमें एक रिक्रूटर आपकी मदद करेंगे। वे यहीं जवाब देंगे।",
    },
}

LANGUAGE_WORDS = {
    "en": ("english", "ஆங்கிலம்", "अंग्रेज़ी", "अंग्रेजी"),
    "ta": ("tamil", "தமிழ்"),
    "hi": ("hindi", "हिंदी", "हिन्दी"),
}
YES_WORDS = {"yes", "y", "ok", "okay", "agree", "ஆம்", "சரி", "हाँ", "हां", "haan"}


def t(key: str, language: str, **values) -> str:
    table = TEXTS[key]
    text = table.get(language) or table["en"]
    return text.format(**values) if values else text
