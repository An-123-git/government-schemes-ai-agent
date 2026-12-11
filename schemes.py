"""Government scheme catalogue and eligibility engine.

Rules are simplified summaries of central-government schemes. Verify every rule
and amount against the official `source` link before relying on it — scheme
rules and amounts change often. Add state schemes by appending to SCHEMES.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Optional

# --------------------------------------------------------------------------
# Profile fields
# --------------------------------------------------------------------------
FIELDS: dict[str, dict] = {
    "age": {"type": "number", "label": "Age", "q": "How old are you?"},
    "gender": {"type": "enum", "label": "Gender", "options": ["female", "male", "other"],
               "q": "Are you a man, a woman, or other?"},
    "state": {"type": "text", "label": "State", "q": "Which state do you live in?"},
    "area": {"type": "enum", "label": "Area", "options": ["rural", "urban"],
             "q": "Do you live in a village (rural) or a town/city (urban)?"},
    "category": {"type": "enum", "label": "Social category", "options": ["general", "obc", "sc", "st"],
                 "q": "Which category do you belong to: General, OBC, SC or ST?"},
    "marital_status": {"type": "enum", "label": "Marital status",
                       "options": ["married", "unmarried", "widowed", "divorced"],
                       "q": "Are you married, unmarried, widowed or divorced?"},
    "occupation": {"type": "enum", "label": "Occupation",
                   "options": ["farmer", "agri_labourer", "unorganised_worker", "street_vendor", "artisan",
                               "small_business", "salaried_private", "govt_employee", "student", "homemaker",
                               "unemployed", "retired", "other"],
                   "q": "What work do you do? (farming, daily-wage work, street vending, a craft, a shop, "
                        "a job, studying, homemaker, or not working)"},
    "annual_income": {"type": "number", "label": "Household income per year (₹)",
                      "q": "Roughly how much does your whole household earn per month?"},
    "is_bpl": {"type": "bool", "label": "BPL / AAY / priority ration card",
               "q": "Does your family have a BPL, Antyodaya or priority-household ration card?"},
    "has_bank_account": {"type": "bool", "label": "Has a bank account",
                         "q": "Do you have a bank account in your own name?"},
    "owns_farmland": {"type": "bool", "label": "Owns farmland", "q": "Do you own any farmland in your name?"},
    "land_acres": {"type": "number", "label": "Farmland (acres)", "q": "How much farmland do you own, in acres?"},
    "owns_pucca_house": {"type": "bool", "label": "Family owns a pucca house",
                         "q": "Does your family own a pucca (brick and cement) house?"},
    "has_lpg_connection": {"type": "bool", "label": "Household has LPG connection",
                           "q": "Does your household already have an LPG gas connection?"},
    "pays_income_tax": {"type": "bool", "label": "Paid income tax last year",
                        "q": "Did you pay income tax last year?"},
    "is_govt_employee": {"type": "bool", "label": "Government employee", "q": "Do you work for the government?"},
    "in_epfo_esic": {"type": "bool", "label": "PF / ESIC member",
                     "q": "Is PF (EPFO) or ESIC deducted from your salary?"},
    "has_daughter_under_10": {"type": "bool", "label": "Daughter below 10",
                              "q": "Do you have a daughter below 10 years of age?"},
    "has_child_under_6": {"type": "bool", "label": "Child below 6",
                          "q": "Do you have a child below 6 years of age?"},
    "is_pregnant": {"type": "bool", "label": "Pregnant / delivered in last year",
                    "q": "Are you pregnant, or have you had a baby in the last year?"},
    "has_disability": {"type": "bool", "label": "Has a disability", "q": "Do you have a disability?"},
    "disability_percent": {"type": "number", "label": "Disability %",
                           "q": "What disability percentage is written on your disability certificate?"},
    "studying_level": {"type": "enum", "label": "Studying", "options": ["none", "school", "post_matric"],
                       "q": "Are you studying? If yes, in school (up to class 10) or after class 10 "
                            "(11th, 12th, college, ITI, diploma)?"},
}

OPTION_LABELS = {
    "farmer": "Farmer", "agri_labourer": "Farm labourer", "unorganised_worker": "Daily-wage / unorganised worker",
    "street_vendor": "Street vendor", "artisan": "Artisan / craftsperson", "small_business": "Shop / small business",
    "salaried_private": "Private job", "govt_employee": "Government employee", "student": "Student",
    "homemaker": "Homemaker", "unemployed": "Not working", "retired": "Retired", "other": "Other",
    "female": "Female", "male": "Male", "rural": "Village (rural)", "urban": "Town / city (urban)",
    "general": "General", "obc": "OBC", "sc": "SC", "st": "ST", "married": "Married", "unmarried": "Unmarried",
    "widowed": "Widowed", "divorced": "Divorced", "none": "Not studying", "school": "School (up to class 10)",
    "post_matric": "After class 10",
}

UNORGANISED = {"unorganised_worker", "street_vendor", "agri_labourer", "artisan", "homemaker"}

# --------------------------------------------------------------------------
# Normalisation: turns loose answers ("haan", "8,000", "1.2 lakh", "kisan") into clean values
# --------------------------------------------------------------------------
YES = {"true", "yes", "y", "haan", "han", "ha", "ji", "ji haan", "1", "yeah", "yep", "sure", "correct", "right"}
NO = {"false", "no", "n", "nahi", "nahin", "na", "0", "nope", "not", "none", "never"}

SYNONYMS = {
    "gender": {"woman": "female", "f": "female", "mahila": "female", "lady": "female", "girl": "female",
               "man": "male", "m": "male", "purush": "male", "boy": "male", "transgender": "other"},
    "marital_status": {"widow": "widowed", "vidhwa": "widowed", "single": "unmarried", "separated": "divorced"},
    "category": {"gen": "general", "ews": "general", "scheduled caste": "sc", "scheduled tribe": "st",
                 "other backward class": "obc", "backward": "obc"},
    "area": {"village": "rural", "gaon": "rural", "gaanv": "rural", "city": "urban", "town": "urban",
             "shehar": "urban", "metro": "urban"},
    "studying_level": {"college": "post_matric", "11th": "post_matric", "12th": "post_matric",
                       "graduation": "post_matric", "diploma": "post_matric", "iti": "post_matric",
                       "university": "post_matric", "not studying": "none", "no": "none"},
    "occupation": {
        "kisan": "farmer", "agriculture": "farmer", "farming": "farmer", "kheti": "farmer",
        "farm labourer": "agri_labourer", "khet mazdoor": "agri_labourer", "farm worker": "agri_labourer",
        "labourer": "unorganised_worker", "laborer": "unorganised_worker", "daily wage": "unorganised_worker",
        "mazdoor": "unorganised_worker", "construction": "unorganised_worker", "domestic": "unorganised_worker",
        "maid": "unorganised_worker", "driver": "unorganised_worker", "rickshaw": "unorganised_worker",
        "vendor": "street_vendor", "hawker": "street_vendor", "rehri": "street_vendor", "thela": "street_vendor",
        "carpenter": "artisan", "tailor": "artisan", "potter": "artisan", "blacksmith": "artisan",
        "barber": "artisan", "cobbler": "artisan", "weaver": "artisan", "goldsmith": "artisan",
        "mason": "artisan", "washerman": "artisan", "craft": "artisan",
        "business": "small_business", "shop": "small_business", "shopkeeper": "small_business",
        "dukan": "small_business", "trader": "small_business",
        "private job": "salaried_private", "salaried": "salaried_private", "employee": "salaried_private",
        "government": "govt_employee", "govt": "govt_employee", "sarkari": "govt_employee",
        "studying": "student", "housewife": "homemaker", "home maker": "homemaker",
        "unemployed": "unemployed", "jobless": "unemployed", "not working": "unemployed",
        "pensioner": "retired",
    },
}


def to_bool(v):
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower().strip(".!")
    if s in YES or s.startswith(("yes", "haan", "ji haan")):
        return True
    if s in NO or s.startswith(("no ", "nahi", "nahin")):
        return False
    return None


def to_num(v):
    if v is None or v == "" or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).lower().replace(",", "").strip()
    mult = 1
    if re.search(r"lakh|lac", s):
        mult = 100000
    elif re.search(r"\bk\b|thousand|hazar|hazaar", s):
        mult = 1000
    m = re.search(r"-?\d+(\.\d+)?", s)
    return float(m.group()) * mult if m else None


def to_enum(field_name, v):
    if v is None or v == "":
        return None
    s = str(v).strip().lower()
    opts = FIELDS[field_name]["options"]
    if s in opts:
        return s
    if s.replace(" ", "_") in opts:
        return s.replace(" ", "_")
    syn = SYNONYMS.get(field_name, {})
    if s in syn:
        return syn[s]
    for word, val in sorted(syn.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(word)}\b", s):
            return val
    for o in opts:
        if re.search(rf"\b{re.escape(o)}\b", s):
            return o
    return None


def clean_value(field_name, v):
    t = FIELDS[field_name]["type"]
    if t == "bool":
        return to_bool(v)
    if t == "number":
        return to_num(v)
    if t == "enum":
        return to_enum(field_name, v)
    s = str(v).strip() if v is not None else ""
    return s or None


def normalise(raw: dict) -> dict:
    """Clean a raw profile and fill in safe inferences so fewer questions are needed."""
    raw = dict(raw or {})
    if raw.get("annual_income") in (None, "") and raw.get("monthly_income") not in (None, ""):
        m = to_num(raw.get("monthly_income"))
        raw["annual_income"] = m * 12 if m is not None else None
    p = {}
    for f in FIELDS:
        val = clean_value(f, raw.get(f))
        if val is not None:
            p[f] = val
    if "owns_farmland" not in p and "land_acres" in p:
        p["owns_farmland"] = p["land_acres"] > 0
    if p.get("owns_farmland") is False:
        p.setdefault("land_acres", 0.0)
    occ = p.get("occupation")
    if occ:
        p.setdefault("is_govt_employee", occ == "govt_employee")
        if occ != "student":
            p.setdefault("studying_level", "none")
        if occ in UNORGANISED | {"farmer", "unemployed", "student"}:
            p.setdefault("in_epfo_esic", False)
    inc = p.get("annual_income")
    if inc is not None and inc <= 250000:
        p.setdefault("pays_income_tax", False)
    if p.get("has_disability") is False:
        p.setdefault("disability_percent", 0.0)
    if p.get("gender") in ("male", "other") or (p.get("age") or 0) >= 55:
        p.setdefault("is_pregnant", False)
    age = p.get("age")
    if age is not None and age < 18:
        # Children: skip adult-only questions (land, tax, jobs, pregnancy, own children, marriage).
        for f, v in (("owns_farmland", False), ("land_acres", 0.0), ("pays_income_tax", False),
                     ("is_govt_employee", False), ("in_epfo_esic", False), ("is_pregnant", False),
                     ("has_daughter_under_10", False), ("has_child_under_6", False),
                     ("marital_status", "unmarried")):
            p.setdefault(f, v)
        if age >= 5:
            p.setdefault("occupation", "student")
        if 6 <= age <= 14:
            p.setdefault("studying_level", "school")
    return p


# --------------------------------------------------------------------------
# Scheme model
# --------------------------------------------------------------------------
class Missing(Exception):
    def __init__(self, field_name):
        super().__init__(field_name)
        self.field = field_name


Rule = Callable[[dict, Callable[[str], object]], Optional[tuple]]


@dataclass
class Scheme:
    id: str
    name: str
    category: str
    benefit: str
    documents: list
    apply: str
    source: str
    rule: Optional[Rule] = None
    priority: int = 5
    ministry: str = ""
    tags: list = field(default_factory=list)


def E(*why):
    return ("eligible", list(why))


def L(*why):
    return ("likely", list(why))


def between(n, lo, hi):
    return n is not None and lo <= n <= hi


SCHEMES: list[Scheme] = []


def scheme(**kw):
    def wrap(fn):
        SCHEMES.append(Scheme(rule=fn, **kw))
        return fn
    return wrap


def info(**kw):
    """A scheme listed in the explorer only (no automatic eligibility rule)."""
    SCHEMES.append(Scheme(**kw))


AADHAAR = "Aadhaar card"
BANK = "Bank passbook / account details"
RATION = "Ration card"
INCOME = "Income certificate"
CASTE = "Caste certificate"
PHOTO = "Passport-size photo"
MOBILE = "Mobile number linked to Aadhaar"

# ---------------------------- Health ----------------------------
@scheme(id="pmjay", name="Ayushman Bharat PM-JAY", category="Health", priority=1,
        ministry="Ministry of Health & Family Welfare",
        benefit="Free hospital treatment up to ₹5 lakh per family per year at empanelled hospitals",
        documents=[AADHAAR, RATION, MOBILE],
        apply="Check your name at beneficiary.nha.gov.in, or visit a CSC or empanelled hospital",
        source="https://pmjay.gov.in")
def _pmjay(p, need):
    if need("age") >= 70:
        return E("All senior citizens aged 70+ are covered (Ayushman Vay Vandana card), whatever their income")
    if need("is_bpl"):
        return L("Deprived families (SECC 2011 list) and priority ration-card holders are covered; "
                 "confirm your name on the beneficiary list")
    return None


@scheme(id="jsy", name="Janani Suraksha Yojana (JSY)", category="Health", priority=3,
        ministry="Ministry of Health & Family Welfare",
        benefit="Cash help for giving birth in a government or accredited hospital (about ₹600–1,400 "
                "depending on state and area)",
        documents=[AADHAAR, "MCP / pregnancy registration card", BANK, "BPL card or SC/ST certificate"],
        apply="Register the pregnancy with your ASHA worker or nearest government health centre",
        source="https://nhm.gov.in")
def _jsy(p, need):
    if need("gender") != "female" or not need("is_pregnant"):
        return None
    if need("is_bpl") or p.get("category") in ("sc", "st"):
        return E("You are pregnant", "You are from a BPL / SC / ST family")
    return None


@scheme(id="jssk", name="Janani Shishu Suraksha Karyakram (JSSK)", category="Health", priority=4,
        ministry="Ministry of Health & Family Welfare",
        benefit="Completely free delivery (including C-section), medicines, tests, food and transport "
                "at government hospitals, plus free care for sick newborns",
        documents=[AADHAAR, "MCP / pregnancy registration card"],
        apply="Go to any government hospital or health centre; no application needed",
        source="https://nhm.gov.in")
def _jssk(p, need):
    if need("gender") == "female" and need("is_pregnant"):
        return E("All pregnant women delivering in government hospitals are covered")
    return None


@scheme(id="janaushadhi", name="PM Bhartiya Janaushadhi Pariyojana", category="Health", priority=9,
        ministry="Department of Pharmaceuticals",
        benefit="Quality generic medicines at 50–90% lower prices at Jan Aushadhi Kendras",
        documents=["Doctor's prescription"],
        apply="Buy at any Jan Aushadhi Kendra (find one at janaushadhi.gov.in)",
        source="https://janaushadhi.gov.in")
def _janaushadhi(p, need):
    return E("Open to everyone")


info(id="ran", name="Rashtriya Arogya Nidhi", category="Health",
     ministry="Ministry of Health & Family Welfare",
     benefit="One-time financial help for BPL patients with life-threatening illness treated at "
             "government super-speciality hospitals",
     documents=[AADHAAR, RATION, INCOME, "Doctor's estimate of treatment cost"],
     apply="Apply through the treating government hospital", source="https://main.mohfw.gov.in")

info(id="dialysis", name="PM National Dialysis Programme", category="Health",
     ministry="Ministry of Health & Family Welfare",
     benefit="Free dialysis for BPL patients at district hospitals",
     documents=[AADHAAR, RATION], apply="Ask at your district hospital", source="https://nhm.gov.in")

# ---------------------------- Housing & utilities ----------------------------
@scheme(id="pmay_g", name="PM Awas Yojana – Gramin (PMAY-G)", category="Housing", priority=2,
        ministry="Ministry of Rural Development",
        benefit="₹1.2 lakh (plains) or ₹1.3 lakh (hilly areas) to build a pucca house, plus toilet "
                "support and 90 days of MGNREGA wages",
        documents=[AADHAAR, BANK, "MGNREGA job card", "Self-declaration of no pucca house"],
        apply="Through your Gram Panchayat (selection by Awaas+ survey); track at pmayg.nic.in",
        source="https://pmayg.nic.in")
def _pmay_g(p, need):
    if need("owns_pucca_house") or need("area") != "rural":
        return None
    if need("is_bpl") or p.get("category") in ("sc", "st"):
        return L("You live in a village", "Your family does not own a pucca house",
                 "Final selection is by the Awaas+ survey")
    return None


@scheme(id="pmay_u", name="PM Awas Yojana – Urban 2.0 (PMAY-U)", category="Housing", priority=2,
        ministry="Ministry of Housing & Urban Affairs",
        benefit="Up to about ₹2.5 lakh help to build or buy a house, or an interest subsidy on a home loan",
        documents=[AADHAAR, INCOME, BANK, "Self-declaration of no pucca house anywhere in India"],
        apply="Apply at pmay-urban.gov.in or your municipal office",
        source="https://pmay-urban.gov.in")
def _pmay_u(p, need):
    if need("owns_pucca_house") or need("area") != "urban":
        return None
    inc = need("annual_income")
    if inc > 900000:
        return None
    seg = "EWS (up to ₹3 lakh)" if inc <= 300000 else "LIG (₹3–6 lakh)" if inc <= 600000 else "MIG (₹6–9 lakh)"
    return L("Your family does not own a pucca house", f"Your income is in the {seg} group")


@scheme(id="ujjwala", name="PM Ujjwala Yojana", category="Housing", priority=4,
        ministry="Ministry of Petroleum & Natural Gas",
        benefit="Free LPG connection, first refill and stove, plus a subsidy on refills",
        documents=[AADHAAR, RATION, BANK, "Self-declaration of being a poor household"],
        apply="Apply at pmuy.gov.in or your nearest LPG distributor", source="https://pmuy.gov.in")
def _ujjwala(p, need):
    if need("gender") != "female" or need("age") < 18 or need("has_lpg_connection"):
        return None
    if need("is_bpl") or p.get("category") in ("sc", "st"):
        return L("You are an adult woman", "Your household has no LPG connection",
                 "You are from a poor / SC / ST household")
    return None


@scheme(id="surya_ghar", name="PM Surya Ghar Muft Bijli Yojana", category="Housing", priority=6,
        ministry="Ministry of New & Renewable Energy",
        benefit="Subsidy of up to ₹78,000 for rooftop solar and up to 300 units of free electricity a month",
        documents=[AADHAAR, "Latest electricity bill", BANK, "Proof of house ownership"],
        apply="Apply at pmsuryaghar.gov.in", source="https://pmsuryaghar.gov.in")
def _surya(p, need):
    if need("owns_pucca_house"):
        return L("Your family owns a house with a roof", "You need your own electricity connection")
    return None


@scheme(id="pmgkay", name="PM Garib Kalyan Anna Yojana (free ration)", category="Food", priority=2,
        ministry="Department of Food & Public Distribution",
        benefit="Free food grains: 5 kg per person per month (35 kg per family for Antyodaya cards)",
        documents=[RATION, AADHAAR],
        apply="Collect from your fair-price ration shop; apply for a ration card at your state food department",
        source="https://nfsa.gov.in")
def _pmgkay(p, need):
    if need("is_bpl"):
        return E("Your family holds a priority / Antyodaya ration card")
    return None


# ---------------------------- Agriculture ----------------------------
@scheme(id="pm_kisan", name="PM-KISAN", category="Agriculture", priority=1,
        ministry="Ministry of Agriculture & Farmers Welfare",
        benefit="₹6,000 a year, paid as three instalments of ₹2,000 into your bank account",
        documents=[AADHAAR, "Land records (khatauni / 7-12 / patta)", BANK],
        apply="Register at pmkisan.gov.in (Farmers Corner → New Farmer Registration) or at a CSC",
        source="https://pmkisan.gov.in")
def _pm_kisan(p, need):
    if not need("owns_farmland") or need("is_govt_employee") or need("pays_income_tax"):
        return None
    return E("You own farmland in your name", "You are not a government employee or income-tax payer")


@scheme(id="pm_kmy", name="PM Kisan Maan-Dhan (farmer pension)", category="Agriculture", priority=5,
        ministry="Ministry of Agriculture & Farmers Welfare",
        benefit="₹3,000 a month pension after age 60; the government matches your contribution (₹55–200/month)",
        documents=[AADHAAR, "Land records", BANK], apply="Enrol at a CSC or maandhan.in",
        source="https://maandhan.in")
def _pm_kmy(p, need):
    if not need("owns_farmland") or need("land_acres") > 4.94 or not between(need("age"), 18, 40):
        return None
    return E("You are a small farmer (up to 2 hectares)", "You are between 18 and 40")


@scheme(id="pmfby", name="PM Fasal Bima Yojana (crop insurance)", category="Agriculture", priority=3,
        ministry="Ministry of Agriculture & Farmers Welfare",
        benefit="Crop insurance against drought, flood, pests and disease; you pay only 2% (kharif), "
                "1.5% (rabi) or 5% (commercial crops)",
        documents=[AADHAAR, "Land records or tenancy agreement", "Sowing certificate", BANK],
        apply="Through your bank, CSC, or pmfby.gov.in before the season's cut-off date",
        source="https://pmfby.gov.in")
def _pmfby(p, need):
    if need("occupation") == "farmer" or p.get("owns_farmland"):
        return E("You grow crops (owners and tenant farmers can both join)")
    return None


@scheme(id="kcc", name="Kisan Credit Card (KCC)", category="Agriculture", priority=3,
        ministry="Ministry of Agriculture & Farmers Welfare",
        benefit="Low-interest crop loans (about 4% a year when repaid on time) for seeds, fertiliser and "
                "farm needs; also for fishers and animal farmers",
        documents=[AADHAAR, "Land records", PHOTO, BANK],
        apply="Apply at any bank branch (PM-KISAN farmers can use a simple one-page form)",
        source="https://pmkisan.gov.in")
def _kcc(p, need):
    if need("occupation") == "farmer" or p.get("owns_farmland"):
        return E("You are a farmer")
    return None


@scheme(id="soil_health", name="Soil Health Card", category="Agriculture", priority=8,
        ministry="Ministry of Agriculture & Farmers Welfare",
        benefit="Free soil testing with advice on which fertilisers to use and how much",
        documents=[AADHAAR, "Land details"], apply="Ask your Krishi Vigyan Kendra or block agriculture office",
        source="https://soilhealth.dac.gov.in")
def _shc(p, need):
    if need("occupation") == "farmer" or p.get("owns_farmland"):
        return E("You are a farmer")
    return None


@scheme(id="pm_kusum", name="PM-KUSUM (solar pumps)", category="Agriculture", priority=7,
        ministry="Ministry of New & Renewable Energy",
        benefit="Large subsidy on solar irrigation pumps (about 60% from Centre and state combined)",
        documents=[AADHAAR, "Land records", BANK],
        apply="Apply on your state's renewable-energy agency portal",
        source="https://pmkusum.mnre.gov.in")
def _kusum(p, need):
    if need("owns_farmland"):
        return L("You own farmland", "Availability depends on your state's quota")
    return None


# ---------------------------- Pension & social security ----------------------------
@scheme(id="ignoaps", name="Indira Gandhi National Old Age Pension", category="Pension", priority=2,
        ministry="Ministry of Rural Development (NSAP)",
        benefit="Monthly pension: ₹200 (age 60–79) or ₹500 (80+) from the Centre, plus your state's top-up",
        documents=[AADHAAR, "Age proof", RATION, BANK],
        apply="Block / tehsil social welfare office or your state pension portal", source="https://nsap.nic.in")
def _ignoaps(p, need):
    if need("age") >= 60 and need("is_bpl"):
        return E("You are 60 or older", "Your family is BPL")
    return None


@scheme(id="ignwps", name="Indira Gandhi National Widow Pension", category="Pension", priority=2,
        ministry="Ministry of Rural Development (NSAP)",
        benefit="₹300 a month from the Centre (₹500 at 80+), plus your state's top-up",
        documents=[AADHAAR, "Husband's death certificate", RATION, BANK],
        apply="Block / tehsil social welfare office or your state pension portal", source="https://nsap.nic.in")
def _ignwps(p, need):
    if need("gender") != "female" or need("age") < 40 or need("marital_status") != "widowed":
        return None
    if need("is_bpl"):
        return E("You are a widow aged 40 or above", "Your family is BPL")
    return None


@scheme(id="igndps", name="Indira Gandhi National Disability Pension", category="Disability", priority=2,
        ministry="Ministry of Rural Development (NSAP)",
        benefit="₹300 a month from the Centre (₹500 at 80+), plus your state's top-up",
        documents=[AADHAAR, "Disability certificate (80% or more)", RATION, BANK],
        apply="Block / tehsil social welfare office", source="https://nsap.nic.in")
def _igndps(p, need):
    if not need("has_disability") or need("disability_percent") < 80 or need("age") < 18:
        return None
    if need("is_bpl"):
        return E("You have a disability of 80% or more", "Your family is BPL")
    return None


info(id="nfbs", name="National Family Benefit Scheme", category="Pension",
     ministry="Ministry of Rural Development (NSAP)",
     benefit="₹20,000 one-time help to a BPL family when the main earning member (age 18–59) dies",
     documents=[AADHAAR, "Death certificate", RATION, BANK],
     apply="Block / tehsil social welfare office", source="https://nsap.nic.in")


@scheme(id="apy", name="Atal Pension Yojana", category="Pension", priority=5,
        ministry="Ministry of Finance (PFRDA)",
        benefit="Guaranteed pension of ₹1,000–5,000 a month after 60 for a small monthly contribution",
        documents=[AADHAAR, BANK, MOBILE], apply="At your bank or post office", source="https://www.npscra.nsdl.co.in")
def _apy(p, need):
    if between(need("age"), 18, 40) and not need("pays_income_tax"):
        return E("You are between 18 and 40", "You do not pay income tax")
    return None


@scheme(id="pm_sym", name="PM Shram Yogi Maan-Dhan (worker pension)", category="Pension", priority=4,
        ministry="Ministry of Labour & Employment",
        benefit="₹3,000 a month pension after 60; the government matches your contribution (₹55–200/month)",
        documents=[AADHAAR, BANK], apply="Enrol at a CSC or maandhan.in", source="https://maandhan.in")
def _pm_sym(p, need):
    if need("occupation") not in UNORGANISED or not between(need("age"), 18, 40):
        return None
    if need("annual_income") > 180000 or need("in_epfo_esic") or need("pays_income_tax"):
        return None
    return L("You work in the unorganised sector", "You are between 18 and 40",
             "Your own income must be ₹15,000 a month or less")


@scheme(id="nps_traders", name="NPS for Traders (PM Laghu Vyapari Maan-Dhan)", category="Pension", priority=6,
        ministry="Ministry of Labour & Employment",
        benefit="₹3,000 a month pension after 60 for small shopkeepers and traders; government matches "
                "your contribution",
        documents=[AADHAAR, BANK, "GSTIN (if any)"], apply="Enrol at a CSC or maandhan.in",
        source="https://maandhan.in")
def _nps_traders(p, need):
    if need("occupation") == "small_business" and between(need("age"), 18, 40) and not need("pays_income_tax"):
        return L("You run a small shop or trade", "You are between 18 and 40", "Turnover must be under ₹1.5 crore")
    return None


@scheme(id="e_shram", name="e-Shram card", category="Employment", priority=4,
        ministry="Ministry of Labour & Employment",
        benefit="Free UAN card that registers you as an unorganised worker and links you to worker welfare schemes",
        documents=[AADHAAR, MOBILE, BANK], apply="Self-register at eshram.gov.in or at a CSC",
        source="https://eshram.gov.in")
def _e_shram(p, need):
    occ = need("occupation")
    if occ not in UNORGANISED and occ != "farmer":
        return None
    if between(need("age"), 16, 59) and not need("in_epfo_esic") and not need("pays_income_tax"):
        return E("You work in the unorganised sector", "You are between 16 and 59 and not in EPFO / ESIC")
    return None


@scheme(id="scss", name="Senior Citizens Savings Scheme", category="Senior Citizens", priority=6,
        ministry="Ministry of Finance",
        benefit="Safe, government-backed savings with high quarterly interest (about 8.2% in recent years)",
        documents=[AADHAAR, "PAN card", "Age proof", PHOTO], apply="At any post office or authorised bank",
        source="https://www.indiapost.gov.in")
def _scss(p, need):
    if need("age") >= 60:
        return E("You are 60 or older")
    return None


@scheme(id="rvy", name="Rashtriya Vayoshri Yojana", category="Senior Citizens", priority=5,
        ministry="Ministry of Social Justice & Empowerment",
        benefit="Free aids such as walking sticks, hearing aids, spectacles, wheelchairs and dentures for seniors",
        documents=[AADHAAR, "Age proof", "BPL card or income certificate"],
        apply="At assessment camps run by ALIMCO / your district social welfare office",
        source="https://www.alimco.in")
def _rvy(p, need):
    if need("age") < 60:
        return None
    if need("is_bpl") or need("annual_income") <= 180000:
        return E("You are 60 or older", "You are BPL or earn up to ₹15,000 a month")
    return None


# ---------------------------- Insurance & banking ----------------------------
@scheme(id="pmjdy", name="PM Jan Dhan Yojana", category="Banking & Insurance", priority=3,
        ministry="Ministry of Finance",
        benefit="Zero-balance bank account with RuPay card, ₹2 lakh accident cover and overdraft up to ₹10,000",
        documents=[AADHAAR, PHOTO], apply="At any bank branch or bank mitra", source="https://pmjdy.gov.in")
def _pmjdy(p, need):
    if need("age") >= 10 and not need("has_bank_account"):
        return E("You do not have a bank account yet")
    return None


@scheme(id="pmsby", name="PM Suraksha Bima Yojana", category="Banking & Insurance", priority=7,
        ministry="Ministry of Finance",
        benefit="₹2 lakh accident insurance for just ₹20 a year",
        documents=[BANK, AADHAAR], apply="Your bank branch, net banking, or jansuraksha.gov.in",
        source="https://www.jansuraksha.gov.in")
def _pmsby(p, need):
    if between(need("age"), 18, 70):
        return E("You are between 18 and 70")
    return None


@scheme(id="pmjjby", name="PM Jeevan Jyoti Bima Yojana", category="Banking & Insurance", priority=7,
        ministry="Ministry of Finance",
        benefit="₹2 lakh life insurance for ₹436 a year",
        documents=[BANK, AADHAAR], apply="Your bank branch, net banking, or jansuraksha.gov.in",
        source="https://www.jansuraksha.gov.in")
def _pmjjby(p, need):
    if between(need("age"), 18, 50):
        return E("You are between 18 and 50")
    return None


# ---------------------------- Women & children ----------------------------
@scheme(id="ssy", name="Sukanya Samriddhi Yojana", category="Women & Child", priority=4,
        ministry="Ministry of Finance",
        benefit="High-interest, tax-free savings account for your daughter's education and marriage "
                "(from ₹250 a year)",
        documents=["Daughter's birth certificate", "Parent's Aadhaar and PAN", "Address proof"],
        apply="At any post office or authorised bank", source="https://www.indiapost.gov.in")
def _ssy(p, need):
    if need("has_daughter_under_10"):
        return E("You have a daughter below 10 years of age")
    return None


@scheme(id="pmmvy", name="PM Matru Vandana Yojana", category="Women & Child", priority=3,
        ministry="Ministry of Women & Child Development",
        benefit="₹5,000 for the first child, and ₹6,000 if the second child is a girl",
        documents=[AADHAAR, "MCP card", BANK], apply="Through your Anganwadi worker / ASHA or pmmvy.wcd.gov.in",
        source="https://pmmvy.wcd.gov.in")
def _pmmvy(p, need):
    if need("gender") == "female" and need("is_pregnant") and not need("is_govt_employee"):
        return E("You are pregnant or recently delivered", "You are not a government employee")
    return None


@scheme(id="icds", name="Anganwadi services (ICDS / Poshan)", category="Women & Child", priority=5,
        ministry="Ministry of Women & Child Development",
        benefit="Free nutritious food, vaccination, health check-ups and pre-school for children under 6, "
                "and food for pregnant and nursing mothers",
        documents=["Child's birth certificate", AADHAAR], apply="Register at your nearest Anganwadi centre",
        source="https://wcd.gov.in")
def _icds(p, need):
    if p.get("is_pregnant"):
        return E("You are pregnant or nursing")
    if need("has_child_under_6"):
        return E("You have a child below 6 years of age")
    return None


@scheme(id="nrlm", name="DAY-NRLM self-help groups (Lakhpati Didi)", category="Women & Child", priority=6,
        ministry="Ministry of Rural Development",
        benefit="Join a women's self-help group: revolving fund, low-interest bank loans and livelihood training",
        documents=[AADHAAR, BANK], apply="Contact your village's SHG / block mission office",
        source="https://aajeevika.gov.in")
def _nrlm(p, need):
    if need("gender") == "female" and need("area") == "rural" and need("age") >= 18:
        return L("You are a woman living in a village")
    return None


info(id="one_stop", name="One Stop Centre (Sakhi) & Women Helpline 181", category="Women & Child",
     ministry="Ministry of Women & Child Development",
     benefit="Free shelter, legal, medical and police help for women facing violence; call 181",
     documents=["None required"], apply="Call 181 or visit the One Stop Centre in your district",
     source="https://wcd.gov.in")

info(id="bbbp", name="Beti Bachao Beti Padhao", category="Women & Child",
     ministry="Ministry of Women & Child Development",
     benefit="Campaign to protect and educate the girl child (linked to Sukanya Samriddhi and state schemes)",
     documents=["None"], apply="Awareness programme; see your district WCD office", source="https://wcd.gov.in")

# ---------------------------- Education ----------------------------
@scheme(id="post_matric", name="Post-Matric Scholarship (SC / ST / OBC)", category="Education", priority=2,
        ministry="Ministry of Social Justice / Tribal Affairs",
        benefit="Tuition fees and a monthly allowance for studies after class 10",
        documents=[CASTE, INCOME, "Previous marksheet", "Fee receipt", BANK],
        apply="National Scholarship Portal (scholarships.gov.in) or your state portal",
        source="https://scholarships.gov.in")
def _post_matric(p, need):
    if need("studying_level") != "post_matric" or need("category") not in ("sc", "st", "obc"):
        return None
    if need("annual_income") <= 250000:
        return L("You study after class 10", "You are SC / ST / OBC", "Family income is ₹2.5 lakh a year or less")
    return None


@scheme(id="pre_matric", name="Pre-Matric Scholarship (SC / ST / OBC)", category="Education", priority=3,
        ministry="Ministry of Social Justice / Tribal Affairs",
        benefit="Yearly scholarship for school students in classes 9 and 10",
        documents=[CASTE, INCOME, "School bonafide certificate", BANK],
        apply="National Scholarship Portal or your state scholarship portal", source="https://scholarships.gov.in")
def _pre_matric(p, need):
    if need("studying_level") != "school" or need("category") not in ("sc", "st", "obc"):
        return None
    if need("annual_income") <= 250000:
        return L("You study in school", "You are SC / ST / OBC", "Family income is ₹2.5 lakh a year or less")
    return None


@scheme(id="nmmss", name="National Means-cum-Merit Scholarship", category="Education", priority=4,
        ministry="Ministry of Education",
        benefit="₹12,000 a year from class 9 to 12 for students who pass the class-8 NMMS exam",
        documents=["Class 7/8 marksheet", INCOME, BANK],
        apply="Take the NMMS exam in class 8 through your government school; apply on scholarships.gov.in",
        source="https://scholarships.gov.in")
def _nmmss(p, need):
    if need("studying_level") == "school" and need("annual_income") <= 350000:
        return L("You study in school", "Family income is ₹3.5 lakh a year or less", "You must pass the NMMS exam")
    return None


@scheme(id="csss", name="Central Sector Scholarship for College Students", category="Education", priority=4,
        ministry="Ministry of Education",
        benefit="₹12,000 a year in graduation and ₹20,000 a year in post-graduation for meritorious students",
        documents=["Class 12 marksheet", INCOME, "College admission proof", BANK],
        apply="National Scholarship Portal (scholarships.gov.in)", source="https://scholarships.gov.in")
def _csss(p, need):
    if need("studying_level") == "post_matric" and need("annual_income") <= 450000:
        return L("You study after class 10", "Family income is ₹4.5 lakh a year or less",
                 "You need to be in the top 20% of your class-12 board results")
    return None


@scheme(id="vidyalaxmi", name="PM Vidyalaxmi (education loans)", category="Education", priority=5,
        ministry="Ministry of Education",
        benefit="Education loans without collateral or guarantor for top institutions, with 3% interest "
                "help for family income up to ₹8 lakh",
        documents=[AADHAAR, "Admission letter", INCOME, "Fee structure"],
        apply="Apply on the PM-Vidyalaxmi portal (pmvidyalaxmi.co.in)", source="https://pmvidyalaxmi.co.in")
def _vidyalaxmi(p, need):
    if need("studying_level") == "post_matric" and need("annual_income") <= 800000:
        return L("You study after class 10", "Family income is ₹8 lakh a year or less",
                 "Only for admission to listed quality institutions")
    return None


@scheme(id="pm_poshan", name="PM POSHAN (mid-day meal)", category="Education", priority=8,
        ministry="Ministry of Education",
        benefit="Free hot cooked meal every school day for children in government and aided schools",
        documents=["None (school enrolment)"], apply="Automatic for students in government / aided schools",
        source="https://pmposhan.education.gov.in")
def _poshan(p, need):
    if need("studying_level") == "school":
        return L("You study in school (applies in government / aided schools up to class 8)")
    return None


@scheme(id="rte", name="Right to Education (free schooling)", category="Education", priority=1,
        ministry="Ministry of Education",
        benefit="Free and compulsory education from class 1 to 8 in government schools, and 25% of seats "
                "in private schools reserved free for children from weaker sections",
        documents=["Child's birth certificate", AADHAAR, "Income / caste certificate (for private-school quota)"],
        apply="Admission at any government school; for the 25% private-school quota, apply on your state's "
              "RTE admission portal",
        source="https://dsel.education.gov.in")
def _rte(p, need):
    if between(need("age"), 6, 14):
        return E("All children aged 6 to 14 have the right to free schooling")
    return None


@scheme(id="samagra", name="Free textbooks and uniforms (Samagra Shiksha)", category="Education", priority=3,
        ministry="Ministry of Education",
        benefit="Free textbooks and school uniforms for children in government schools (class 1–8)",
        documents=["School enrolment"], apply="Given through your government school",
        source="https://samagra.education.gov.in")
def _samagra(p, need):
    if need("studying_level") == "school" and need("age") <= 14:
        return L("You study in school (applies in government schools up to class 8)")
    return None


@scheme(id="rbsk", name="Rashtriya Bal Swasthya Karyakram (free child health check-ups)", category="Health",
        priority=3, ministry="Ministry of Health & Family Welfare",
        benefit="Free health screening and free treatment for diseases, disabilities and developmental delays "
                "for children up to 18 years",
        documents=[AADHAAR, "School ID (if screened at school)"],
        apply="Screening happens at Anganwadis and government schools; referrals go to the District Early "
              "Intervention Centre",
        source="https://nhm.gov.in")
def _rbsk(p, need):
    if need("age") <= 18:
        return E("All children up to 18 years are covered")
    return None


@scheme(id="inspire_manak", name="INSPIRE-MANAK award", category="Education", priority=6,
        ministry="Department of Science & Technology",
        benefit="₹10,000 for students of class 6–10 with an original science or innovation idea, plus a "
                "chance at national exhibitions",
        documents=["School nomination"], apply="Your school nominates ideas on the INSPIRE-MANAK portal",
        source="https://www.inspireawards-dst.gov.in")
def _manak(p, need):
    if need("studying_level") == "school" and between(need("age"), 10, 16):
        return L("You are a school student aged 10–16", "Your school has to nominate your idea")
    return None


info(id="nos", name="National Overseas Scholarship", category="Education",
     ministry="Ministry of Social Justice & Empowerment",
     benefit="Funding for SC and other eligible students for master's / PhD abroad",
     documents=[CASTE, INCOME, "Admission letter"], apply="nosmsje.gov.in", source="https://nosmsje.gov.in")

# ---------------------------- Employment & skills ----------------------------
@scheme(id="mgnrega", name="MGNREGA (rural job guarantee)", category="Employment", priority=2,
        ministry="Ministry of Rural Development",
        benefit="Up to 100 days of paid work a year for every rural household, at the notified state wage",
        documents=[AADHAAR, PHOTO, BANK], apply="Apply for a job card at your Gram Panchayat",
        source="https://nrega.nic.in")
def _mgnrega(p, need):
    if need("area") == "rural" and need("age") >= 18:
        return E("You live in a village", "You are 18 or older")
    return None


@scheme(id="pmkvy", name="PM Kaushal Vikas Yojana (free skill training)", category="Employment", priority=4,
        ministry="Ministry of Skill Development & Entrepreneurship",
        benefit="Free short-term skill training with a certificate and placement help",
        documents=[AADHAAR, "Education certificates", BANK], apply="Enrol at skillindiadigital.gov.in or a PMKVY centre",
        source="https://www.skillindiadigital.gov.in")
def _pmkvy(p, need):
    if between(need("age"), 15, 45) and need("occupation") in ("unemployed", "student", "unorganised_worker",
                                                                 "homemaker", "agri_labourer", "other"):
        return E("You are between 15 and 45 and looking to build skills")
    return None


@scheme(id="ddugky", name="DDU-GKY (rural youth placement training)", category="Employment", priority=5,
        ministry="Ministry of Rural Development",
        benefit="Free residential job training with guaranteed placement offers for poor rural youth",
        documents=[AADHAAR, "BPL / MGNREGA job card", "Education certificates"],
        apply="Contact your district rural development agency or kaushal.rural.gov.in",
        source="https://ddugky.gov.in")
def _ddugky(p, need):
    if need("area") != "rural" or not between(need("age"), 15, 35):
        return None
    if need("is_bpl") or need("annual_income") <= 180000:
        return L("You are a young person from a poor rural family")
    return None


@scheme(id="pm_internship", name="PM Internship Scheme", category="Employment", priority=3,
        ministry="Ministry of Corporate Affairs",
        benefit="12-month internship in a top company with ₹5,000 a month and a one-time ₹6,000 grant",
        documents=[AADHAAR, "Education certificates", BANK], apply="Apply at pminternship.mca.gov.in",
        source="https://pminternship.mca.gov.in")
def _internship(p, need):
    if not between(need("age"), 21, 24):
        return None
    if need("occupation") in ("salaried_private", "govt_employee"):
        return None
    if need("annual_income") <= 800000:
        return L("You are 21 to 24", "Family income is ₹8 lakh a year or less",
                 "You must not be in a full-time job or full-time course")
    return None


# ---------------------------- Business & loans ----------------------------
@scheme(id="pm_vishwakarma", name="PM Vishwakarma", category="Business & Loans", priority=2,
        ministry="Ministry of MSME",
        benefit="₹15,000 toolkit voucher, paid training (₹500/day) and collateral-free loans up to ₹3 lakh at 5%",
        documents=[AADHAAR, MOBILE, BANK, RATION], apply="Register at a CSC (pmvishwakarma.gov.in)",
        source="https://pmvishwakarma.gov.in")
def _vishwakarma(p, need):
    if need("occupation") == "artisan" and need("age") >= 18 and not need("is_govt_employee"):
        return L("You are a traditional artisan (18 trades such as carpenter, tailor, potter, barber)")
    return None


@scheme(id="pm_svanidhi", name="PM SVANidhi", category="Business & Loans", priority=2,
        ministry="Ministry of Housing & Urban Affairs",
        benefit="Collateral-free working-capital loans in stages (up to ₹50,000) with interest subsidy "
                "and digital-payment cashback",
        documents=[AADHAAR, "Vending certificate or letter of recommendation", BANK],
        apply="pmsvanidhi.mohua.gov.in, a CSC or a bank", source="https://pmsvanidhi.mohua.gov.in")
def _svanidhi(p, need):
    if need("occupation") == "street_vendor":
        return L("You are a street vendor")
    return None


@scheme(id="mudra", name="PM Mudra Yojana", category="Business & Loans", priority=4,
        ministry="Ministry of Finance",
        benefit="Business loans without collateral, up to ₹20 lakh (Shishu, Kishore, Tarun, Tarun Plus)",
        documents=[AADHAAR, "PAN card", "Business proof / plan", "Bank statements"],
        apply="Any bank, NBFC or the JanSamarth portal (jansamarth.in)", source="https://www.mudra.org.in")
def _mudra(p, need):
    if need("occupation") in ("small_business", "artisan", "street_vendor"):
        return L("You run or want to grow a small non-farm business")
    return None


@scheme(id="standup", name="Stand-Up India", category="Business & Loans", priority=5,
        ministry="Ministry of Finance",
        benefit="Bank loans from ₹10 lakh to ₹1 crore to start a new enterprise",
        documents=[AADHAAR, "PAN card", "Caste certificate (SC/ST)", "Project report"],
        apply="standupmitra.in or any bank branch", source="https://www.standupmitra.in")
def _standup(p, need):
    if need("occupation") not in ("small_business", "artisan", "unemployed") or need("age") < 18:
        return None
    if need("gender") == "female" or need("category") in ("sc", "st"):
        return L("You are a woman or SC / ST entrepreneur", "Only for a new (greenfield) enterprise")
    return None


@scheme(id="pmegp", name="PMEGP (start your own unit)", category="Business & Loans", priority=4,
        ministry="Ministry of MSME (KVIC)",
        benefit="15–35% subsidy on bank loans to start a new micro enterprise (projects up to ₹50 lakh "
                "manufacturing / ₹20 lakh services)",
        documents=[AADHAAR, "PAN card", "Project report", "Education certificate", CASTE + " (if applicable)"],
        apply="Apply online at kviconline.gov.in/pmegpeportal", source="https://www.kviconline.gov.in")
def _pmegp(p, need):
    if need("age") >= 18 and need("occupation") in ("unemployed", "artisan", "small_business", "student",
                                                    "unorganised_worker", "homemaker"):
        return L("You want to start a new small business", "Higher subsidy for women, SC/ST, OBC and rural applicants")
    return None


info(id="cgtmse", name="Credit Guarantee for Micro & Small Enterprises", category="Business & Loans",
     ministry="Ministry of MSME",
     benefit="Collateral-free loans for MSMEs; the government guarantees the bank",
     documents=["Udyam registration", "Business documents"], apply="Ask your bank", source="https://www.cgtmse.in")

info(id="udyam", name="Udyam Registration (MSME)", category="Business & Loans", ministry="Ministry of MSME",
     benefit="Free MSME registration that unlocks priority loans, subsidies and tenders",
     documents=[AADHAAR, "PAN card"], apply="udyamregistration.gov.in", source="https://udyamregistration.gov.in")

# ---------------------------- Disability ----------------------------
@scheme(id="udid", name="UDID card (Unique Disability ID)", category="Disability", priority=3,
        ministry="Department of Empowerment of Persons with Disabilities",
        benefit="One national disability card, the gateway to every disability benefit and concession",
        documents=[AADHAAR, PHOTO, "Medical records"], apply="Apply at swavlambancard.gov.in",
        source="https://www.swavlambancard.gov.in")
def _udid(p, need):
    if need("has_disability"):
        return E("You have a disability")
    return None


@scheme(id="adip", name="ADIP (free aids and appliances)", category="Disability", priority=3,
        ministry="Department of Empowerment of Persons with Disabilities",
        benefit="Free or subsidised wheelchairs, hearing aids, tricycles, artificial limbs and other aids",
        documents=[AADHAAR, "Disability certificate (40%+)", INCOME],
        apply="ALIMCO camps or your district disability rehabilitation centre", source="https://www.alimco.in")
def _adip(p, need):
    if not need("has_disability") or need("disability_percent") < 40:
        return None
    if need("annual_income") <= 360000:
        return E("You have a disability of 40% or more", "Income is ₹30,000 a month or less")
    return None


info(id="pwd_scholarship", name="Scholarships for Students with Disabilities", category="Disability",
     ministry="Department of Empowerment of Persons with Disabilities",
     benefit="Pre-matric, post-matric and top-class scholarships for students with 40%+ disability",
     documents=["Disability certificate", INCOME, "Marksheet"], apply="scholarships.gov.in",
     source="https://scholarships.gov.in")

CATEGORIES = sorted({s.category for s in SCHEMES})


# --------------------------------------------------------------------------
# Engine
# --------------------------------------------------------------------------
def check(raw_profile: dict) -> dict:
    p = normalise(raw_profile)

    def need(f):
        if f not in p:
            raise Missing(f)
        return p[f]

    matched, blocking = [], {}
    for s in SCHEMES:
        if s.rule is None:
            continue
        try:
            r = s.rule(p, need)
        except Missing as e:
            blocking.setdefault(e.field, []).append(re.sub(r"\s*\(.*?\)", "", s.name))
            continue
        if r:
            status, why = r
            matched.append({"id": s.id, "name": s.name, "category": s.category, "status": status,
                            "why": why, "benefit": s.benefit, "documents": s.documents, "apply": s.apply,
                            "source": s.source, "priority": s.priority, "ministry": s.ministry})
    matched.sort(key=lambda m: (m["status"] != "eligible", m["priority"]))
    ask_next = [{"field": f, "question": FIELDS[f]["q"], "unlocks": len(names), "for_schemes": names}
                for f, names in sorted(blocking.items(), key=lambda kv: -len(kv[1]))]
    answered = sum(1 for f in FIELDS if f in p)
    return {
        "profile": p,
        "schemes": matched,
        "eligible": [m for m in matched if m["status"] == "eligible"],
        "likely": [m for m in matched if m["status"] == "likely"],
        "ask_next": ask_next,
        "undecided": sum(len(v) for v in blocking.values()),
        "completeness": round(100 * answered / len(FIELDS)),
    }


def find_scheme(text: str):
    t = text.lower()
    for s in SCHEMES:
        names = {s.id.replace("_", " "), s.name.lower()}
        short = re.sub(r"\(.*?\)", "", s.name.lower()).strip()
        names.add(short)
        if any(n and n in t for n in names):
            return s
    return None
