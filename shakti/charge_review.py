"""Flag all reported positive paid extra charges, independent of survey sentiment."""
from __future__ import annotations
from decimal import Decimal,InvalidOperation
from datetime import datetime, timezone
from pathlib import Path
import json,os,re,tempfile,unicodedata
# Whole digit or unambiguous Indian/Western grouping, plus paise.
_NUM=r"(?:\d{1,12}|\d{1,3}(?:,\d{3}){1,3}|\d{1,2}(?:,\d{2}){1,4},\d{3})(?:\.\d{1,2})?"
_MONEY=re.compile(r"(?:₹|rs\.?|inr)?\s*("+_NUM+r")\s*(?:रुपये|रुपए|रुपया|rupees?)?(?:\s+(?:लिए|लिये|लिया|ले लिए|दिए|दिये|दिया)\s+(?:थे|था|है|हैं))?(?:\s+(?:जी|मैडम|सर|madam|sir))?[।.! ]*",re.I)
_DEMAND=re.compile(r"मांग[ाेी]|माँग[ाेी]|मांगे|माँगे|बोला था|\b(?:demand(?:ed)?|asked for|quoted|quote|requested payment)\b",re.I)
_PAID=re.compile(r"(?:लिए|लिये|लिया|ले लिए|दिए|दिये|दिया|दे दिए|दे दिया|चुकाए|भुगतान किया)|\b(?:paid|took|gave|charged|payment was made)\b",re.I)
_DENIED=re.compile(r"(?:नहीं|नही)\s+(?:दिए|दिये|दिया|लिए|लिये|लिया)|(?:दिए|दिये|लिए|लिये)\s+(?:नहीं|नही)|\b(?:did not pay|didn't pay|never paid|no money was paid|did not take|didn't take)\b",re.I)

def normalize_amount(value):
    if isinstance(value,bool) or value is None:return None
    raw=str(value).strip()
    if not re.fullmatch(_NUM,raw):return None
    try:
        n=Decimal("".join(str(int(c)) if c.isdecimal() else c for c in raw.replace(",","")))
    except (InvalidOperation,ValueError):return None
    if n<0 or n>=Decimal("1000000000000"):return None
    return format(n,"f").rstrip("0").rstrip(".") if "." in format(n,"f") else format(n,"f")

def literal_amount(text):
    text=unicodedata.normalize("NFC",text)
    match=_MONEY.fullmatch(text.strip())
    if match:return normalize_amount(match[1])
    # Unambiguous standalone number + unit, e.g. एक करोड़ or five thousand.
    # Do not parse a multi-number sentence or a payment demand.
    word_groups={1:"one ek एक",2:"two do दो दोन",3:"three teen तीन",4:"four char chaar चार",
        5:"five panch paanch पांच पाँच पाच",6:"six chhe छह सहा",7:"seven saat सात",
        8:"eight aath आठ",9:"nine nau नौ नऊ",10:"ten das दस दहा",11:"eleven ग्यारह अकरा",
        12:"twelve बारह बारा",15:"fifteen pandrah पंद्रह पन्द्रह पंधरा",20:"twenty bees बीस वीस",
        25:"पच्चीस पंचवीस",30:"thirty तीस",40:"forty चालीस चाळीस",50:"fifty पचास पन्नास",
        60:"sixty साठ",70:"seventy सत्तर",80:"eighty अस्सी ऐंशी",90:"ninety नब्बे नव्वद",100:"hundred सौ शंभर"}
    NUM={unicodedata.normalize("NFC",word):n for n,words in word_groups.items() for word in words.split()}
    UNITS={10000000:r"करोड़|करोड|crores?|karod|karor|cr",100000:r"लाख|lakhs?|lacs?",
           1000000:r"millions?",1000:r"हज़ार|हजार|hazar|hazaar|hajar|thousand|k"}
    words="|".join(re.escape(w) for w in sorted(NUM,key=len,reverse=True))
    units={k:unicodedata.normalize("NFC",v) for k,v in {**UNITS,100:r"hundred|सौ|शंभर"}.items()}
    unit_pattern="|".join(units.values())
    phrase=re.fullmatch(r"(?:"+r"₹|rs\.?|inr)?\s*(?P<num>\d{1,8}|"+words+
        r")\s+(?P<unit>"+unit_pattern+r")\s*(?:रुपये|रुपए|rupees?)?"
        r"(?:\s+(?:लिए|लिये|लिया|दिए|दिये|दिया)\s+(?:थे|था|है|हैं))?"
        r"(?:\s+(?:जी|मैडम|सर|madam|sir))?[।.! ]*",text.strip().casefold())
    if not phrase:return None
    n=NUM.get(phrase["num"])
    if n is None:n=int(phrase["num"])
    unit=next((v for v,pat in units.items() if re.fullmatch(pat,phrase["unit"])),None)
    return normalize_amount(str(n*unit)) if unit is not None else None

def demanded_only(text):
    # Questions, explicit denials, and statements containing both demand and
    # payment must be handled separately; never transform a mere request into payment.
    return bool(_DEMAND.search(text) and not _PAID.search(text) and not text.strip().endswith("?"))

def denied_payment(text):
    return bool(_DEMAND.search(text) and _DENIED.search(text) and
                not _PAID.search(re.sub(r"\bgave (?:me|us) (?:a|the) quote\b","",_DENIED.sub("",text),flags=re.I)) and not text.strip().endswith("?"))

def clarify(lang):
    return {"hi":"क्या आपने वह रकम वास्तव में दी थी?","en":"Did you actually pay that amount?","mr":"तुम्ही ती रक्कम प्रत्यक्षात दिली होती का?"}[lang]

def flag_path(base,call_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",call_id):raise ValueError("Invalid call ID")
    return Path(base)/"charge_management"/(call_id+".json")

def save_flag(base,record,source="live"):
    amount=normalize_amount(record.get("extra_charge_amount"))
    if record.get("extra_charge")!="yes" or amount is None or Decimal(amount)<=0:
        return None
    path=flag_path(base,record["call_id"])
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    existing=get_flag(base,record["call_id"])
    if existing:return existing
    flag={"call_id":record["call_id"],"reported_paid_inr":amount,"status":"pending_management_review",
          "source":source,"verification":"customer_report_unverified",
          "created_at":datetime.now(timezone.utc).isoformat(),
          "ratings":{k:record.get(k) for k in ("service","timely","behaviour")}}
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".pending-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(flag,f,ensure_ascii=False)
        try:os.link(tmp,path)
        except FileExistsError:return get_flag(base,record["call_id"])
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return flag

def get_flag(base,call_id):
    try:
        obj=json.loads(flag_path(base,call_id).read_text(encoding="utf-8"))
        if isinstance(obj,dict) and obj.get("call_id")==call_id:return obj
    except (OSError,ValueError,TypeError):pass
    return None

def pending(base,limit=100):
    rows=[]
    for p in (Path(base)/"charge_management").glob("*.json"):
        flag=get_flag(base,p.stem)
        if flag and flag.get("status")=="pending_management_review":rows.append(flag)
    rows.sort(key=lambda f:f.get("created_at",""),reverse=True)
    return rows[:max(1,min(limit,500))]

def backfill(base):
    count=0
    for p in Path(base).glob("*.json"):
        try:
            record=json.loads(p.read_text(encoding="utf-8"))
            if record.get("call_id")!=p.stem:continue
            if not get_flag(base,p.stem) and save_flag(base,record,source="historical_record_unverified"):
                count+=1
        except (OSError,ValueError,TypeError,KeyError,AttributeError):continue
    return count

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("command",choices=("list","backfill"))
    args=parser.parse_args()
    base=Path(os.getenv("CALLS_DIR") or Path(__file__).parent.parent/"data"/"calls")
    if args.command=="backfill":print("Historical records flagged (unverified):",backfill(base))
    else:print(json.dumps(pending(base),ensure_ascii=False,indent=2))
