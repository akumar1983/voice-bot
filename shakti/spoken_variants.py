"""Call-stable, local greetings and closings; never use a model to pick wording."""
import os
import secrets

OPENINGS={
"hi":(
 "नमस्ते {customer_name} जी, मैं शक्ति पंप्स से सुहानी कॉल कर रही हूँ। आपकी शिकायत संख्या {complaint_number} का समाधान हो गया है। क्या आपके पास हमें अपना कीमती फीडबैक देने के लिए समय है?",
 "हेलो {customer_name} जी, शक्ति पंप्स से सुहानी बोल रही हूँ। सर्विस पर बात करें?",
 "नमस्कार {customer_name} जी। सुहानी बोल रही हूँ, शक्ति पंप्स से। सर्विस पर थोड़ी बात कर पाएँगे?",
 "नमस्ते {customer_name} जी, शक्ति पंप्स से सुहानी बोल रही हूँ। सर्विस पर दो मिनट मिलेंगे?",
 "हेलो {customer_name} जी, सुहानी शक्ति पंप्स से। पंप की सर्विस पर फीडबैक दे पाएँगे?",
),
"hinglish":(
 "हेलो {customer_name} जी, सुहानी शक्ति पंप्स से। Service पर बात हो सकती है?",
 "नमस्ते {customer_name} जी, मैं सुहानी, शक्ति पंप्स से। Service का feedback दे पाएँगे?",
 "हेलो {customer_name} जी। सुहानी बोल रही हूँ, शक्ति पंप्स से। Service पर थोड़ी बात कर पाएँगे?",
 "नमस्कार {customer_name} जी, शक्ति पंप्स से सुहानी। Service पर दो मिनट बात करें?",
 "नमस्ते {customer_name} जी, मैं सुहानी, शक्ति पंप्स से। Feedback के लिए थोड़ा time मिलेगा?",
),
"en":(
 "Hello {customer_name}, Suhani from Shakti Pumps, about service request {complaint_number}. Can we talk?",
 "Hi {customer_name}, this is Suhani from Shakti Pumps. Can we discuss service request {complaint_number}?",
 "Hello {customer_name}, Suhani here from Shakti Pumps. Is now a good time for feedback on {complaint_number}?",
 "Hi {customer_name}, I'm Suhani from Shakti Pumps. Have a minute to discuss your service request {complaint_number}?",
 "Hello {customer_name}, I'm Suhani, calling from Shakti Pumps about request {complaint_number}. May I ask about your service?",
),
"mr":(
 "नमस्कार {customer_name} जी, मी सुहानी, शक्ती पंप्समधून. तक्रार {complaint_number} बद्दल बोलूया का?",
 "हॅलो {customer_name} जी, शक्ती पंप्समधून सुहानी बोलतेय. तक्रार {complaint_number} विषयी थोडं बोलता येईल का?",
 "नमस्कार {customer_name} जी, मी सुहानी, शक्ती पंप्सकडून. सेवा क्रमांक {complaint_number} बद्दल तुमचं मत सांगाल का?",
 "हॅलो {customer_name} जी, सुहानी शक्ती पंप्समधून. तक्रार {complaint_number} बद्दल बोलायला वेळ आहे का?",
 "नमस्कार {customer_name} जी। सुहानी बोलतेय, शक्ती पंप्समधून. सेवा क्रमांक {complaint_number} बद्दल थोडं बोलूया का?",
),
}
# Two independent sets for each language: thank actual feedback or only time.
# Don't promise any action and don't use a cheerful goodbye on explicit distress.
FEEDBACK={
"hi":(
 "अपना कीमती फीडबैक देने के लिए धन्यवाद। आपका दिन शुभ हो।",
 "आपकी राय बताने के लिए बहुत शुक्रिया। अपना ख़याल रखिए।",
 "आपने समय निकालकर फीडबैक दिया, बहुत धन्यवाद। अच्छा दिन हो आपका।",
 "आपकी बात हमारे लिए अहम है। फीडबैक देने के लिए शुक्रिया।",
 "बहुत-बहुत शुक्रिया, आपने अपना फीडबैक दिया। अपना ख़याल रखिए।",
),
"hinglish":(
 "अपना कीमती फीडबैक देने के लिए धन्यवाद। आपका दिन शुभ हो।",
 "Feedback देने के लिए बहुत शुक्रिया। अपना ख़याल रखिए।",
 "आपने time निकालकर feedback दिया, बहुत धन्यवाद।",
 "आपकी राय हमारे लिए अहम है। Feedback देने के लिए शुक्रिया।",
 "बहुत शुक्रिया, आपका feedback मिल गया। अपना ख़याल रखिए।",
),
"en":(
 "Thank you for giving your valuable feedback. Have a good day.",
 "Thank you for giving your valuable feedback. Take care.",
 "Thank you for giving your valuable feedback. I appreciate your time.",
 "I appreciate your time. Thank you for giving your valuable feedback.",
 "Thank you for giving your valuable feedback. All the best.",
),
"mr":(
 "तुमच्या मौल्यवान अभिप्रायाबद्दल धन्यवाद. तुमचा दिवस चांगला जावो.",
 "तुमचं मत सांगितल्याबद्दल मनापासून धन्यवाद. काळजी घ्या.",
 "वेळ काढून अभिप्राय दिलात, त्याबद्दल खूप धन्यवाद.",
 "तुमचं मत आमच्यासाठी महत्त्वाचं आहे. अभिप्राय दिल्याबद्दल धन्यवाद.",
 "अभिप्राय दिल्याबद्दल खूप आभार. तुमचा दिवस छान जावो.",
),
}
TIME={
"hi":(
 "अपना कीमती समय देने के लिए धन्यवाद। आपका दिन शुभ हो।",
 "आपके समय के लिए बहुत शुक्रिया। अपना ख़याल रखिए।",
 "आपने समय निकाला, इसके लिए धन्यवाद।",
 "समय देने के लिए आपका बहुत धन्यवाद। अच्छा दिन हो आपका।",
 "हमसे बात करने के लिए शुक्रिया। अपना ख़याल रखिए।",
),
"hinglish":(
 "अपना कीमती समय देने के लिए धन्यवाद। आपका दिन शुभ हो।",
 "अपना time देने के लिए बहुत शुक्रिया। अपना ख़याल रखिए।",
 "आपने time निकाला, बहुत धन्यवाद।",
 "आपके time के लिए शुक्रिया। अच्छा दिन हो आपका।",
 "बात करने के लिए शुक्रिया। अपना ख़याल रखिए।",
),
"en":(
 "Thank you for giving us your valuable time. Have a good day.",
 "Thank you for your time. Take care.",
 "Thanks for taking a moment to speak with me.",
 "I appreciate your time. Have a good day.",
 "Thank you for speaking with me today. Take care.",
),
"mr":(
 "तुमचा मौल्यवान वेळ दिल्याबद्दल धन्यवाद. तुमचा दिवस चांगला जावो.",
 "वेळ दिल्याबद्दल खूप धन्यवाद. काळजी घ्या.",
 "तुम्ही वेळ काढलात, त्याबद्दल मनापासून धन्यवाद.",
 "तुमच्या वेळेबद्दल आभार. तुमचा दिवस छान जावो.",
 "आमच्याशी बोलल्याबद्दल धन्यवाद. काळजी घ्या.",
),
}
def enabled():
    return os.getenv("SHAKTI_GREETING_VARIANTS","on").lower()!="off"
def pick():
    return secrets.randbelow(5)
def style(flow):
    return "hinglish" if flow.language=="hi" and flow.hinglish else flow.language
def opening(flow,fallback):
    return OPENINGS[style(flow)][flow._greeting_variant] if enabled() and flow.info.call_id else fallback
def farewell(flow,has_feedback,fallback):
    # Existing brief illness/stop/wrong-person lines take priority.
    if not enabled() or not flow.info.call_id or flow.answers.outcome in ("wrong_person","stopped_by_customer","customer_silent","time_limit"):
        return fallback
    return (FEEDBACK if has_feedback else TIME)[style(flow)][flow._farewell_variant]
