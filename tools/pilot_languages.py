"""The four exact fictional statements authorized for local technical testing."""

STATEMENTS = {
    "en": "The water pipe is leaking.",
    "hi": "पानी की पाइप से पानी रिस रहा है।",
    "mr": "पाण्याच्या पाईपमधून पाणी गळत आहे.",
    "mixed": "पाइप leak हो रहा है near the park.",
}

# Text shown only when the corresponding validated field is still missing.
QUESTIONS = {
    "en": {
        "location": "Where is the leak?",
        "onset": "When did you first notice the leak?",
        "description": "What problem would you like to report?",
    },
    "hi": {
        "location": "पानी कहाँ रिस रहा है?",
        "onset": "आपने रिसाव पहली बार कब देखा?",
        "description": "आप किस समस्या की शिकायत करना चाहते हैं?",
    },
    "mr": {
        "location": "पाणी कुठे गळत आहे?",
        "onset": "पाणी गळताना तुम्हाला पहिल्यांदा कधी दिसले?",
        "description": "तुम्हाला कोणती समस्या नोंदवायची आहे?",
    },
    "mixed": {
        "location": "पाइप किस जगह leak हो रहा है?",
        "onset": "आपने leak पहली बार कब देखा?",
        "description": "आप किस problem की शिकायत करना चाहते हैं?",
    },
}


def next_question(language, fields):
    requested = fields.get("clarify")
    if requested and fields.get(requested) is None:
        return QUESTIONS[language][requested]
    for field in ("description", "location", "onset"):
        if fields.get(field) is None:
            return QUESTIONS[language][field]
    return None
