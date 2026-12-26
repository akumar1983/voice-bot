"""Opening and fallback prompts, in Hindi, English and Marathi.

Edit wording here. Text in {braces} is filled in for each call.
"""

LANGUAGES = {"hi": "hi-IN", "en": "en-IN", "mr": "mr-IN"}

LINES: dict[str, dict[str, str]] = {
    "continue_feedback": {
        "hi": "क्या मैं अगला सवाल पूछूँ?",
        "en": "May I ask the next question?",
        "mr": "पुढचा प्रश्न विचारू का?",
    },
    "skip_reason": {
        "hi": "कोई बात नहीं, वजह बताना ज़रूरी नहीं है।",
        "en": "That’s okay, you can skip the reason.",
        "mr": "हरकत नाही, कारण सांगणं आवश्यक नाही.",
    },
    "purpose": {
        "hi": "मैं आपके पंप की सर्विस के बारे में राय लेने के लिए फ़ोन कर रही हूँ।",
        "en": "I’m calling for your feedback on the pump service.",
        "mr": "पंपाच्या सेवेबद्दल तुमचं मत जाणून घेण्यासाठी फोन केला आहे.",
    },
    "remaining": {
        "hi": "जी, सर्विस के बारे में कुछ और सवाल हैं। आप आगे बात करना चाहेंगे?",
        "en": "There are a few more questions about the service. Would you like to continue?",
        "mr": "सेवेबद्दल अजून काही प्रश्न आहेत. पुढे बोलायचं का?",
    },
    "unwell": {
        "hi": "माफ़ कीजिए, मैंने आपको परेशान किया। आप आराम कीजिए। उम्मीद है आप जल्दी ठीक हो जाएँगे।",
        "en": "I’m sorry I disturbed you. I’ll let you rest. Take care.",
        "mr": "त्रास दिल्याबद्दल माफ करा. तुम्ही आराम करा, मी फोन ठेवते.",
    },
    "disturbed": {
        "hi": "परेशान करने के लिए माफ़ कीजिए। मैं फ़ोन रखती हूँ।",
        "en": "Sorry for disturbing you. I’ll end the call now.",
        "mr": "त्रास दिल्याबद्दल माफ करा. मी फोन ठेवते.",
    },
    "greeting": {
        "hi": "नमस्ते {customer_name} जी, मैं शक्ति पंप्स से सुहानी कॉल कर रही हूँ। आपकी शिकायत संख्या {complaint_number} का समाधान हो गया है। क्या आपके पास हमें अपना कीमती फीडबैक देने के लिए समय है?",
        "en": "Hello {customer_name}, Suhani from Shakti Pumps, about service request {complaint_number}. Can we talk?",
        "mr": "नमस्कार {customer_name} जी, मी सुहानी, शक्ती पंप्समधून. तक्रार {complaint_number} बद्दल बोलूया का?",
    },
    "thanks_start": {
        "hi": "शुक्रिया।",
        "en": "Thanks.",
        "mr": "धन्यवाद. तुम्ही हो किंवा नाही असं उत्तर देऊ शकता.",
    },
    "ask_callback_time": {
        "hi": "कोई बात नहीं, फिर कब फ़ोन करूँ आपको?",
        "en": "Of course. When should I call back?",
        "mr": "हरकत नाही. मी पुन्हा कधी फोन करू?",
    },
    "callback_confirmed": {
        "hi": "जी, मैंने समय नोट कर लिया है।",
        "en": "Thanks, I’ve noted the time.",
        "mr": "ठीक आहे, तुमची वेळ नोंदवली आहे.",
    },
    "service": {
        "hi": "आप {person} के काम से खुश हैं?",
        "en": "Were you happy with the {person}’s work?",
        "mr": "{person} यांनी दिलेल्या सेवेबद्दल तुम्ही समाधानी आहात का?",
    },
    "timely": {
        "hi": "आपकी समस्या समय पर हल हुई थी?",
        "en": "Was your complaint resolved on time?",
        "mr": "तुमच्या तक्रारीचे निराकरण वेळेवर झाले का?",
    },
    "behaviour": {
        "hi": "क्या {person} ने आपसे अच्छे से बात की?",
        "en": "Did the {person} treat you well?",
        "mr": "{person} यांच्या वागणुकीबद्दल तुम्ही समाधानी आहात का?",
    },
    "ask_reason": {
        "hi": "माफ़ कीजिएगा। क्या परेशानी हुई थी?",
        "en": "I’m sorry to hear that. What happened?",
        "mr": "माफ करा. काय अडचण आली होती?",
    },
    "reason_noted": {
        "hi": "समझ गई। मैंने ये बात लिख ली है।",
        "en": "Thanks for explaining. I’ve noted that.",
        "mr": "समजलं. मी नोंद केली आहे.",
    },
    "extra_charge": {
        "hi": "क्या {person} ने आपसे अलग से पैसे लिए थे?",
        "en": "Did the {person} take any kind of extra charge from you?",
        "mr": "{person} यांनी तुमच्याकडून कोणत्याही प्रकारचे अतिरिक्त शुल्क घेतले आहे का?",
    },
    "ask_amount": {
        "hi": "कितने रुपये लिए थे?",
        "en": "How much was charged?",
        "mr": "किती शुल्क घेतले होते?",
    },
    "amount_noted": {
        "hi": "मैनेजमेंट की जाँच के लिए रकम दर्ज की।",
        "en": "I’ve noted the reported amount for management review.",
        "mr": "ही रक्कम व्यवस्थापनाच्या तपासणीसाठी नोंदवली आहे.",
    },
    "referral": {
        "hi": "क्या किसी जानकार को शक्ति पंप्स सुझाएँगे?",
        "en": "Would you recommend Shakti Pumps to someone you know?",
        "mr": "तुमच्या ओळखीच्या कोणाला तुम्ही शक्ती पंप्स सुचवाल का?",
    },
    "ask_referral_name": {
        "hi": "उनका नाम क्या है?",
        "en": "Okay, please tell me the name.",
        "mr": "ठीक आहे, कृपया नाव सांगा.",
    },
    "ask_referral_number": {
        "hi": "और उनका मोबाइल नंबर क्या है?",
        "en": "Now please tell me the number.",
        "mr": "कृपया आता नंबर सांगा.",
    },
    "invalid_number": {
        "hi": "माफ़ कीजिए, पूरा नंबर सुनाई नहीं दिया। दस अंकों का नंबर फिर से बताएँगे?",
        "en": "Sorry, I did not get the full number. Please repeat the ten digit mobile number.",
        "mr": "माफ करा, मला पूर्ण नंबर मिळाला नाही. कृपया दहा अंकी मोबाइल नंबर पुन्हा सांगा.",
    },
    "thanks_end": {
        "hi": "हमसे बात करने के लिए शुक्रिया।",
        "en": "Thanks for sharing your experience.",
        "mr": "वेळ दिल्याबद्दल धन्यवाद.",
    },
    "goodbye": {
        "hi": "आपका दिन शुभ हो।",
        "en": "Have a great day.",
        "mr": "तुमचा दिवस शुभ असो.",
    },
    # The lines below are not in the flow chart. They cover what real callers do.
    "not_understood": {
        "hi": "माफ़ कीजिए, मैं समझ नहीं पाई।",
        "en": "Sorry, I did not understand that.",
        "mr": "माफ करा, मला समजले नाही.",
    },
    "cannot_answer": {
        "hi": "इसकी जानकारी मेरे पास नहीं है, इसके लिए कृपया शक्ति पंप्स कस्टमर केयर से संपर्क कीजिए।",
        "en": "I do not have that information. Please contact Shakti Pumps customer care for this.",
        "mr": "ही माहिती माझ्याकडे नाही, त्यासाठी कृपया शक्ती पंप्स कस्टमर केअरशी संपर्क साधा.",
    },
    "are_you_there": {
        "hi": "हैलो, क्या आप लाइन पर हैं?",
        "en": "Hello, are you there?",
        "mr": "हॅलो, तुम्ही लाइनवर आहात का?",
    },
    "wrong_person": {
        "hi": "असुविधा के लिए माफ़ कीजिए।",
        "en": "Sorry for the inconvenience.",
        "mr": "गैरसोयीबद्दल क्षमस्व.",
    },
    "stopped": {
        "hi": "ठीक है, आपके समय के लिए धन्यवाद।",
        "en": "Okay, thank you for your time.",
        "mr": "ठीक आहे, तुमच्या वेळेबद्दल धन्यवाद.",
    },
}

PERSON = {
    "engineer": {"hi": "इंजीनियर", "en": "engineer", "mr": "इंजिनिअर"},
    "freelancer": {"hi": "फ्रीलांसर", "en": "freelancer", "mr": "फ्रीलान्सर"},
}
