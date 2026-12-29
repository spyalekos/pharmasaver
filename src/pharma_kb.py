import json
import os
import re
import sqlite3
import sys
import urllib.parse
import urllib.request

import database

# ------------------------------------------------------------------
# Built-in Greek & International Common Drug Dictionary
# ------------------------------------------------------------------
COMMON_GREEK_DRUGS: dict[str, dict] = {
    "depon": {"drug_class": "Αναλγητικά / Αντιπυρετικά", "ingredients": [{"name_en": "Paracetamol", "name_el": "Παρακεταμόλη", "strength": "500", "unit": "mg", "atc_code": "N02BE01", "drug_class": "Αναλγητικά"}]},
    "panadol": {"drug_class": "Αναλγητικά / Αντιπυρετικά", "ingredients": [{"name_en": "Paracetamol", "name_el": "Παρακεταμόλη", "strength": "500", "unit": "mg", "atc_code": "N02BE01", "drug_class": "Αναλγητικά"}]},
    "apotel": {"drug_class": "Αναλγητικά / Αντιπυρετικά", "ingredients": [{"name_en": "Paracetamol", "name_el": "Παρακεταμόλη", "strength": "500", "unit": "mg", "atc_code": "N02BE01", "drug_class": "Αναλγητικά"}]},
    "salospir": {"drug_class": "Αντιαιμοπεταλιακά / Σαλικυλικά", "ingredients": [{"name_en": "Acetylsalicylic acid", "name_el": "Ακετυλοσαλικυλικό οξύ", "strength": "100", "unit": "mg", "atc_code": "B01AC06", "drug_class": "Αντιαιμοπεταλιακά"}]},
    "aspirin": {"drug_class": "ΜΣΑΦ / Σαλικυλικά", "ingredients": [{"name_en": "Acetylsalicylic acid", "name_el": "Ακετυλοσαλικυλικό οξύ", "strength": "500", "unit": "mg", "atc_code": "N02BA01", "drug_class": "ΜΣΑΦ"}]},
    "brilique": {"drug_class": "Αντιαιμοπεταλιακά", "ingredients": [{"name_en": "Ticagrelor", "name_el": "Τικαγρελόρη", "strength": "90", "unit": "mg", "atc_code": "B01AC24", "drug_class": "Αντιαιμοπεταλιακά"}]},
    "plavix": {"drug_class": "Αντιαιμοπεταλιακά", "ingredients": [{"name_en": "Clopidogrel", "name_el": "Κλοπιδογρέλη", "strength": "75", "unit": "mg", "atc_code": "B01AC04", "drug_class": "Αντιαιμοπεταλιακά"}]},
    "eliquis": {"drug_class": "Αντιπηκτικά (DOAC)", "ingredients": [{"name_en": "Apixaban", "name_el": "Απιξαμπάνη", "strength": "5", "unit": "mg", "atc_code": "B01AF02", "drug_class": "Αντιπηκτικά"}]},
    "xarelto": {"drug_class": "Αντιπηκτικά (DOAC)", "ingredients": [{"name_en": "Rivaroxaban", "name_el": "Ριβαροξαμπάνη", "strength": "20", "unit": "mg", "atc_code": "B01AF01", "drug_class": "Αντιπηκτικά"}]},
    "sintrom": {"drug_class": "Αντιπηκτικά (Κουμαρινικά)", "ingredients": [{"name_en": "Acenocoumarol", "name_el": "Ακενοκουμαρόλη", "strength": "4", "unit": "mg", "atc_code": "B01AA07", "drug_class": "Αντιπηκτικά"}]},
    "lopresor": {"drug_class": "Β-αναστολείς", "ingredients": [{"name_en": "Metoprolol", "name_el": "Μετοπρολόλη", "strength": "100", "unit": "mg", "atc_code": "C07AB02", "drug_class": "Β-αναστολείς"}]},
    "concor": {"drug_class": "Β-αναστολείς", "ingredients": [{"name_en": "Bisoprolol", "name_el": "Βισοπρολόλη", "strength": "5", "unit": "mg", "atc_code": "C07AB07", "drug_class": "Β-αναστολείς"}]},
    "norvasc": {"drug_class": "Αναστολείς Διαύλων Ασβεστίου", "ingredients": [{"name_en": "Amlodipine", "name_el": "Αμλοδιπίνη", "strength": "5", "unit": "mg", "atc_code": "C08CA01", "drug_class": "Αναστολείς Διαύλων Ασβεστίου"}]},
    "lasix": {"drug_class": "Διουρητικά Αγκύλης", "ingredients": [{"name_en": "Furosemide", "name_el": "Φουροσεμίδη", "strength": "40", "unit": "mg", "atc_code": "C03CA01", "drug_class": "Διουρητικά"}]},
    "aldactone": {"drug_class": "Καλιοσυντηρητικά Διουρητικά", "ingredients": [{"name_en": "Spironolactone", "name_el": "Σπιρονολακτόνη", "strength": "25", "unit": "mg", "atc_code": "C03DA01", "drug_class": "Διουρητικά"}]},
    "diovan": {"drug_class": "Ανταγωνιστές Υποδοχέων Αγγειοτασίνης (ARB)", "ingredients": [{"name_en": "Valsartan", "name_el": "Βαλσαρτάνη", "strength": "160", "unit": "mg", "atc_code": "C09CA03", "drug_class": "Αναστολείς RAAS"}]},
    "co-diovan": {"drug_class": "Αντιυπερτασικά (ARB + Διουρητικό)", "ingredients": [{"name_en": "Valsartan", "name_el": "Βαλσαρτάνη", "strength": "160", "unit": "mg", "atc_code": "C09DA03", "drug_class": "Αναστολείς RAAS"}, {"name_en": "Hydrochlorothiazide", "name_el": "Υδροχλωροθειαζίδη", "strength": "12.5", "unit": "mg", "atc_code": "C03AA03", "drug_class": "Διουρητικά"}]},
    "triatec": {"drug_class": "Αναστολείς ΜΕΑ (ACEi)", "ingredients": [{"name_en": "Ramipril", "name_el": "Ραμιπρίλη", "strength": "5", "unit": "mg", "atc_code": "C09AA05", "drug_class": "Αναστολείς RAAS"}]},
    "tritace": {"drug_class": "Αναστολείς ΜΕΑ (ACEi)", "ingredients": [{"name_en": "Ramipril", "name_el": "Ραμιπρίλη", "strength": "5", "unit": "mg", "atc_code": "C09AA05", "drug_class": "Αναστολείς RAAS"}]},
    "coversyl": {"drug_class": "Αναστολείς ΜΕΑ (ACEi)", "ingredients": [{"name_en": "Perindopril", "name_el": "Περινδοπρίλη", "strength": "5", "unit": "mg", "atc_code": "C09AA04", "drug_class": "Αναστολείς RAAS"}]},
    "glucophage": {"drug_class": "Αντιδιαβητικά (Διγουανίδια)", "ingredients": [{"name_en": "Metformin", "name_el": "Μετφορμίνη", "strength": "850", "unit": "mg", "atc_code": "A10BA02", "drug_class": "Αντιδιαβητικά"}]},
    "januvia": {"drug_class": "Αντιδιαβητικά (DPP-4)", "ingredients": [{"name_en": "Sitagliptin", "name_el": "Σιταγλιπτίνη", "strength": "100", "unit": "mg", "atc_code": "A10BH01", "drug_class": "Αντιδιαβητικά"}]},
    "jardiance": {"drug_class": "Αντιδιαβητικά (SGLT2)", "ingredients": [{"name_en": "Empagliflozin", "name_el": "Εμπαγλιφλοζίνη", "strength": "10", "unit": "mg", "atc_code": "A10BK03", "drug_class": "Αντιδιαβητικά"}]},
    "crestor": {"drug_class": "Στατίνες", "ingredients": [{"name_en": "Rosuvastatin", "name_el": "Ροσουβαστατίνη", "strength": "20", "unit": "mg", "atc_code": "C10AA07", "drug_class": "Στατίνες"}]},
    "rosuben": {"drug_class": "Στατίνες", "ingredients": [{"name_en": "Rosuvastatin", "name_el": "Ροσουβαστατίνη", "strength": "20", "unit": "mg", "atc_code": "C10AA07", "drug_class": "Στατίνες"}]},
    "rosuben plus": {"drug_class": "Υπολιπιδαιμικά (Στατίνη + Εζετιμίμπη)", "ingredients": [{"name_en": "Rosuvastatin", "name_el": "Ροσουβαστατίνη", "strength": "40", "unit": "mg", "atc_code": "C10BA06", "drug_class": "Στατίνες"}, {"name_en": "Ezetimibe", "name_el": "Εζετιμίμπη", "strength": "10", "unit": "mg", "atc_code": "C10AX09", "drug_class": "Υπολιπιδαιμικά"}]},
    "lipitor": {"drug_class": "Στατίνες", "ingredients": [{"name_en": "Atorvastatin", "name_el": "Ατορβαστατίνη", "strength": "20", "unit": "mg", "atc_code": "C10AA05", "drug_class": "Στατίνες"}]},
    "zocor": {"drug_class": "Στατίνες", "ingredients": [{"name_en": "Simvastatin", "name_el": "Σιμβαστατίνη", "strength": "20", "unit": "mg", "atc_code": "C10AA01", "drug_class": "Στατίνες"}]},
    "losec": {"drug_class": "Αναστολείς Αντλίας Πρωτονίων (PPI)", "ingredients": [{"name_en": "Omeprazole", "name_el": "Ομεπραζόλη", "strength": "20", "unit": "mg", "atc_code": "A02BC01", "drug_class": "Γαστροπροστασία (PPI)"}]},
    "omez": {"drug_class": "Αναστολείς Αντλίας Πρωτονίων (PPI)", "ingredients": [{"name_en": "Omeprazole", "name_el": "Ομεπραζόλη", "strength": "20", "unit": "mg", "atc_code": "A02BC01", "drug_class": "Γαστροπροστασία (PPI)"}]},
    "nexium": {"drug_class": "Αναστολείς Αντλίας Πρωτονίων (PPI)", "ingredients": [{"name_en": "Esomeprazole", "name_el": "Εσομεπραζόλη", "strength": "40", "unit": "mg", "atc_code": "A02BC05", "drug_class": "Γαστροπροστασία (PPI)"}]},
    "pantium": {"drug_class": "Αναστολείς Αντλίας Πρωτονίων (PPI)", "ingredients": [{"name_en": "Pantoprazole", "name_el": "Παντοπραζόλη", "strength": "40", "unit": "mg", "atc_code": "A02BC02", "drug_class": "Γαστροπροστασία (PPI)"}]},
    "controloc": {"drug_class": "Αναστολείς Αντλίας Πρωτονίων (PPI)", "ingredients": [{"name_en": "Pantoprazole", "name_el": "Παντοπραζόλη", "strength": "40", "unit": "mg", "atc_code": "A02BC02", "drug_class": "Γαστροπροστασία (PPI)"}]},
    "t4": {"drug_class": "Θυρεοειδικές Ορμόνες", "ingredients": [{"name_en": "Levothyroxine", "name_el": "Λεβοθυροξίνη", "strength": "100", "unit": "mcg", "atc_code": "H03AA01", "drug_class": "Θυρεοειδικές Ορμόνες"}]},
    "thyroxine": {"drug_class": "Θυρεοειδικές Ορμόνες", "ingredients": [{"name_en": "Levothyroxine", "name_el": "Λεβοθυροξίνη", "strength": "100", "unit": "mcg", "atc_code": "H03AA01", "drug_class": "Θυρεοειδικές Ορμόνες"}]},
    "amoxil": {"drug_class": "Πενικιλίνες", "ingredients": [{"name_en": "Amoxicillin", "name_el": "Αμοξικιλλίνη", "strength": "500", "unit": "mg", "atc_code": "J01CA04", "drug_class": "Πενικιλίνες"}]},
    "augmentin": {"drug_class": "Πενικιλίνες", "ingredients": [{"name_en": "Amoxicillin", "name_el": "Αμοξικιλλίνη", "strength": "875", "unit": "mg", "atc_code": "J01CR02", "drug_class": "Πενικιλίνες"}, {"name_en": "Clavulanic acid", "name_el": "Κλαβουλανικό οξύ", "strength": "125", "unit": "mg", "atc_code": "J01CR02", "drug_class": "Πενικιλίνες"}]},
    "klaricid": {"drug_class": "Μακρολίδες", "ingredients": [{"name_en": "Clarithromycin", "name_el": "Κλαριθρομυκίνη", "strength": "500", "unit": "mg", "atc_code": "J01FA09", "drug_class": "Μακρολίδες"}]},
    "ciproxin": {"drug_class": "Κινολόνες", "ingredients": [{"name_en": "Ciprofloxacin", "name_el": "Σιπροφλοξασίνη", "strength": "500", "unit": "mg", "atc_code": "J01MA02", "drug_class": "Κινολόνες"}]},
    "tavanic": {"drug_class": "Κινολόνες", "ingredients": [{"name_en": "Levofloxacin", "name_el": "Λεβοφλοξασίνη", "strength": "500", "unit": "mg", "atc_code": "J01MA12", "drug_class": "Κινολόνες"}]},
    "brufen": {"drug_class": "Μη Στεροειδή Αντιφλεγμονώδη (ΜΣΑΦ)", "ingredients": [{"name_en": "Ibuprofen", "name_el": "Ιβουπροφαίνη", "strength": "400", "unit": "mg", "atc_code": "M01AE01", "drug_class": "ΜΣΑΦ"}]},
    "nurofen": {"drug_class": "Μη Στεροειδή Αντιφλεγμονώδη (ΜΣΑΦ)", "ingredients": [{"name_en": "Ibuprofen", "name_el": "Ιβουπροφαίνη", "strength": "400", "unit": "mg", "atc_code": "M01AE01", "drug_class": "ΜΣΑΦ"}]},
    "algofren": {"drug_class": "Μη Στεροειδή Αντιφλεγμονώδη (ΜΣΑΦ)", "ingredients": [{"name_en": "Ibuprofen", "name_el": "Ιβουπροφαίνη", "strength": "400", "unit": "mg", "atc_code": "M01AE01", "drug_class": "ΜΣΑΦ"}]},
    "voltaren": {"drug_class": "Μη Στεροειδή Αντιφλεγμονώδη (ΜΣΑΦ)", "ingredients": [{"name_en": "Diclofenac", "name_el": "Δικλοφενάκη", "strength": "50", "unit": "mg", "atc_code": "M01AB05", "drug_class": "ΜΣΑΦ"}]},
    "mesulid": {"drug_class": "Μη Στεροειδή Αντιφλεγμονώδη (ΜΣΑΦ)", "ingredients": [{"name_en": "Nimesulide", "name_el": "Νιμεσουλίδη", "strength": "100", "unit": "mg", "atc_code": "M01AX17", "drug_class": "ΜΣΑΦ"}]},
    "ponstan": {"drug_class": "Μη Στεροειδή Αντιφλεγμονώδη (ΜΣΑΦ)", "ingredients": [{"name_en": "Mefenamic acid", "name_el": "Μεφεναμικό οξύ", "strength": "500", "unit": "mg", "atc_code": "M01AG01", "drug_class": "ΜΣΑΦ"}]},
    "zyrtec": {"drug_class": "Αντιισταμινικά", "ingredients": [{"name_en": "Cetirizine", "name_el": "Σετιριζίνη", "strength": "10", "unit": "mg", "atc_code": "R06AE07", "drug_class": "Αντιισταμινικά"}]},
    "aerius": {"drug_class": "Αντιισταμινικά", "ingredients": [{"name_en": "Desloratadine", "name_el": "Δεσλοραταδίνη", "strength": "5", "unit": "mg", "atc_code": "R06AX27", "drug_class": "Αντιισταμινικά"}]},
    "angised": {"drug_class": "Νιτρώδη", "ingredients": [{"name_en": "Nitroglycerin", "name_el": "Νιτρογλυκερίνη", "strength": "0.5", "unit": "mg", "atc_code": "C01DA02", "drug_class": "Νιτρώδη"}]},
    "angcor": {"drug_class": "Αναστολείς Διαύλων Ασβεστίου", "ingredients": [{"name_en": "Diltiazem", "name_el": "Διλτιαζέμη", "strength": "60", "unit": "mg", "atc_code": "C08DB01", "drug_class": "Αναστολείς Διαύλων Ασβεστίου"}]},
    "cordarone": {"drug_class": "Αντιαρρυθμικά", "ingredients": [{"name_en": "Amiodarone", "name_el": "Αμιωδαρόνη", "strength": "200", "unit": "mg", "atc_code": "C01BD01", "drug_class": "Αντιαρρυθμικά"}]},
}

# Substance synonyms / Greek -> English canonical mapping
SUBSTANCE_ALIASES: dict[str, str] = {
    "acetaminophen": "paracetamol",
    "παρακεταμόλη": "paracetamol",
    "aspirin": "acetylsalicylic acid",
    "ακετυλοσαλικυλικό οξύ": "acetylsalicylic acid",
    "ασπιρίνη": "acetylsalicylic acid",
    "τικαγρελόρη": "ticagrelor",
    "κλοπιδογρέλη": "clopidogrel",
    "απιξαμπάνη": "apixaban",
    "ριβαροξαμπάνη": "rivaroxaban",
    "ακενοκουμαρόλη": "acenocoumarol",
    "warfarin": "acenocoumarol",
    "μετοπρολόλη": "metoprolol",
    "βισοπρολόλη": "bisoprolol",
    "αμλοδιπίνη": "amlodipine",
    "φουροσεμίδη": "furosemide",
    "σπιρονολακτόνη": "spironolactone",
    "βαλσαρτάνη": "valsartan",
    "ραμιπρίλη": "ramipril",
    "περινδοπρίλη": "perindopril",
    "μετφορμίνη": "metformin",
    "ροσουβαστατίνη": "rosuvastatin",
    "ατορβαστατίνη": "atorvastatin",
    "σιμβαστατίνη": "simvastatin",
    "ομεπραζόλη": "omeprazole",
    "εσομεπραζόλη": "esomeprazole",
    "παντοπραζόλη": "pantoprazole",
    "λεβοθυροξίνη": "levothyroxine",
    "αμοξικιλλίνη": "amoxicillin",
    "κλαριθρομυκίνη": "clarithromycin",
    "σιπροφλοξασίνη": "ciprofloxacin",
    "λεβοφλοξασίνη": "levofloxacin",
    "ιβουπροφαίνη": "ibuprofen",
    "δικλοφενάκη": "diclofenac",
    "νιμεσουλίδη": "nimesulide",
    "μεφεναμικό οξύ": "mefenamic acid",
    "αμιωδαρόνη": "amiodarone",
    "διλτιαζέμη": "diltiazem",
    "ασβέστιο": "calcium",
    "σίδηρος": "iron",
}


def canonical_substance(name: str) -> str:
    clean = re.sub(r"\s+", " ", (name or "").strip().lower())
    return SUBSTANCE_ALIASES.get(clean, clean)


# ------------------------------------------------------------------
# Curated Offline DDI Dataset (based on DDInter 2.0 clinical pairs)
# Key: frozenset({canon_a, canon_b}) -> interaction dict
# ------------------------------------------------------------------
_DDINTER_PAIRS: list[tuple[str, str, str, str, str]] = [
    ("clopidogrel", "omeprazole", "major", "Μείωση της αντιαιμοπεταλιακής δράσης της κλοπιδογρέλης λόγω αναστολής του CYP2C19 από την ομεπραζόλη.", "Προτιμήστε παντοπραζόλη κατόπιν ιατρικής συμβουλής."),
    ("clopidogrel", "esomeprazole", "major", "Μείωση της ενεργοποίησης της κλοπιδογρέλης από την εσομεπραζόλη (CYP2C19).", "Συμβουλευτείτε καρδιολόγο για εναλλακτική γαστροπροστασία."),
    ("acenocoumarol", "acetylsalicylic acid", "major", "Αυξημένος κίνδυνος σοβαρής αιμορραγίας από συνδυασμό αντιπηκτικού και ασπιρίνης.", "Απαιτείται στενή ιατρική παρακολούθηση και έλεγχος INR."),
    ("acenocoumarol", "ibuprofen", "major", "Σημαντική αύξηση κινδύνου γαστρεντερικής και συστηματικής αιμορραγίας.", "Αποφύγετε τη συγχορήγηση ΜΣΑΦ με αντιπηκτικά."),
    ("acenocoumarol", "diclofenac", "major", "Αυξημένος κίνδυνος αιμορραγίας και μεταβολής του INR.", "Αποφύγετε τη συγχορήγηση — συμβουλευτείτε ιατρό."),
    ("acenocoumarol", "amiodarone", "major", "Η αμιωδαρόνη ενισχύει ισχυρά τη δράση των κουμαρινικών αντιπηκτικών αυξάνοντας το INR.", "Απαιτείται συχνός έλεγχος INR και πιθανή μείωση δόσης."),
    ("acenocoumarol", "clarithromycin", "major", "Η κλαριθρομυκίνη αναστέλλει τον μεταβολισμό των κουμαρινικών, αυξάνοντας τον κίνδυνο αιμορραγίας.", "Επικοινωνήστε με τον ιατρό σας για παρακολούθηση INR."),
    ("apixaban", "acetylsalicylic acid", "moderate", "Αυξημένος κίνδυνος αιμορραγίας κατά τη συγχορήγηση DOAC με αντιαιμοπεταλιακά.", "Χρήση μόνο υπό ρητή καρδιολογική οδηγία."),
    ("apixaban", "ibuprofen", "major", "Συνδυασμός αντιπηκτικού με ΜΣΑΦ αυξάνει σημαντικά τον κίνδυνο αιμορραγίας.", "Αποφύγετε τα ΜΣΑΦ — προτιμήστε παρακεταμόλη εφόσον επιτρέπεται."),
    ("rivaroxaban", "ibuprofen", "major", "Αυξημένος κίνδυνος αιμορραγίας κατά τη συγχορήγηση ριβαροξαμπάνης με ΜΣΑΦ.", "Αποφύγετε τα ΜΣΑΦ και συμβουλευτείτε ιατρό."),
    ("rivaroxaban", "clarithromycin", "major", "Η κλαριθρομυκίνη αυξάνει τα επίπεδα ριβαροξαμπάνης στο αίμα (CYP3A4/P-gp).", "Ενημερώστε τον ιατρό σας πριν τη λήψη αντιβίωσης."),
    ("ticagrelor", "clarithromycin", "major", "Ισχυρή αναστολή CYP3A4: απότομη αύξηση επιπέδων τικαγρελόρης και κινδύνου αιμορραγίας.", "Αντένδειξη συγχορήγησης — απαιτείται εναλλακτικό αντιβιοτικό."),
    ("ticagrelor", "simvastatin", "moderate", "Η τικαγρελόρη αυξάνει τα επίπεδα σιμβαστατίνης (κίνδυνος μυοπάθειας).", "Περιορίστε τη δόση σιμβαστατίνης ή ελέγξτε με τον ιατρό."),
    ("simvastatin", "clarithromycin", "major", "Κίνδυνος σοβαρής μυοπάθειας / ραβδομυόλυσης λόγω αναστολής CYP3A4.", "Προσωρινή διακοπή της στατίνης κατά την αγωγή με κλαριθρομυκίνη (κατόπιν ιατρικής οδηγίας)."),
    ("atorvastatin", "clarithromycin", "moderate", "Αύξηση συγκέντρωσης ατορβαστατίνης και κινδύνου μυαλγιών.", "Παρακολούθηση για μυϊκό πόνο ή αδυναμία."),
    ("simvastatin", "amlodipine", "moderate", "Η αμλοδιπίνη αυξάνει τα επίπεδα σιμβαστατίνης.", "Η ημερήσια δόση σιμβαστατίνης συνήθως δεν πρέπει να υπερβαίνει τα 20 mg."),
    ("levothyroxine", "omeprazole", "moderate", "Οι αναστολείς αντλίας πρωτονίων μειώνουν τη γαστρική απορρόφηση της λεβοθυροξίνης.", "Λήψη λεβοθυροξίνης με άδειο στομάχι, με διαφορά τουλάχιστον 30-60 λεπτών ή σε άλλη ώρα."),
    ("levothyroxine", "pantoprazole", "moderate", "Πιθανή μείωση απορρόφησης της λεβοθυροξίνης.", "Λήψη με χρονικό διαχωρισμό στο ημερολόγιο."),
    ("levothyroxine", "esomeprazole", "moderate", "Πιθανή μείωση απορρόφησης της λεβοθυροξίνης.", "Λήψη με χρονικό διαχωρισμό στο ημερολόγιο."),
    ("levothyroxine", "calcium", "moderate", "Το ασβέστιο δεσμεύει τη λεβοθυροξίνη στο έντερο μειώνοντας την απορρόφηση.", "Λήψη με διαφορά τουλάχιστον 4 ωρών."),
    ("levothyroxine", "iron", "moderate", "Ο σίδηρος μειώνει την απορρόφηση της λεβοθυροξίνης.", "Λήψη με διαφορά τουλάχιστον 4 ωρών."),
    ("ramipril", "spironolactone", "major", "Υψηλός κίνδυνος υπερκαλιαιμίας (αυξημένο κάλιο αίματος).", "Απαιτείται τακτικός έλεγχος καλίου και νεφρικής λειτουργίας."),
    ("valsartan", "spironolactone", "major", "Υψηλός κίνδυνος υπερκαλιαιμίας από συνδυασμό ARB και καλιοσυντηρητικού διουρητικού.", "Απαιτείται τακτικός εργαστηριακός έλεγχος καλίου."),
    ("ramipril", "ibuprofen", "moderate", "Τα ΜΣΑΦ μειώνουν την αντιυπερτασική δράση και επιβαρύνουν τη νεφρική λειτουργία.", "Αποφύγετε τη συστηματική χρήση ΜΣΑΦ."),
    ("valsartan", "ibuprofen", "moderate", "Μείωση αντιυπερτασικής δράσης και κίνδυνος νεφρικής επιβάρυνσης.", "Προτιμήστε εναλλακτικό αναλγητικό κατόπιν ιατρικής συμβουλής."),
    ("metoprolol", "diltiazem", "major", "Αυξημένος κίνδυνος βραδυκαρδίας, υπότασης και κολποκοιλιακού αποκλεισμού.", "Απαιτείται καρδιολογική παρακολούθηση."),
    ("bisoprolol", "diltiazem", "major", "Αυξημένος κίνδυνος σοβαρής βραδυκαρδίας και υπότασης.", "Απαιτείται καρδιολογική παρακολούθηση."),
    ("ciprofloxacin", "calcium", "moderate", "Το ασβέστιο μειώνει δραστικά την απορρόφηση της σιπροφλοξασίνης.", "Λήψη με διαφορά τουλάχιστον 2-4 ωρών."),
    ("metformin", "furosemide", "minor", "Η φουροσεμίδη μπορεί να αυξήσει ελαφρά τα επίπεδα μετφορμίνης.", "Παρακολούθηση σακχάρου αίματος."),
    ("acetylsalicylic acid", "ibuprofen", "moderate", "Η ιβουπροφαίνη μπορεί να ανταγωνιστεί την καρδιοπροστατευτική δράση της χαμηλής δόσης ασπιρίνης.", "Λήψη ιβουπροφαίνης τουλάχιστον 2 ώρες μετά την ασπιρίνη."),
]

DDINTER_MAP: dict[frozenset[str], dict] = {
    frozenset({a, b}): {"severity": sev, "description": desc, "recommendation": rec}
    for a, b, sev, desc, rec in _DDINTER_PAIRS
}


# ------------------------------------------------------------------
# Drug-Food / Beverage Contraindications & Restrictions
# Key: canonical substance -> list of food/beverage rules
# ------------------------------------------------------------------
FOOD_INTERACTIONS: dict[str, list[dict]] = {
    "simvastatin": [
        {
            "food": "Γκρέιπφρουτ (Χυμός & Φρούτο)",
            "severity": "major",
            "description": "ΡΗΤΗ ΑΠΑΓΟΡΕΥΣΗ: Το γκρέιπφρουτ αναστέλλει το ένζυμο CYP3A4, αυξάνοντας επικίνδυνα τα επίπεδα σιμβαστατίνης (κίνδυνος μυοπάθειας / ραβδομυόλυσης).",
            "recommendation": "Αποφύγετε εντελώς το γκρέιπφρουτ καθ' όλη τη διάρκεια της αγωγής.",
        }
    ],
    "atorvastatin": [
        {
            "food": "Γκρέιπφρουτ (Χυμός & Φρούτο)",
            "severity": "major",
            "description": "ΑΠΑΓΟΡΕΥΣΗ / ΠΡΟΣΟΧΗ: Μεγάλες ποσότητες γκρέιπφρουτ αυξάνουν απότομα τη συγκέντρωση ατορβαστατίνης στο αίμα.",
            "recommendation": "Αποφύγετε το γκρέιπφρουτ και τον χυμό του.",
        }
    ],
    "amiodarone": [
        {
            "food": "Γκρέιπφρουτ (Χυμός & Φρούτο)",
            "severity": "major",
            "description": "ΡΗΤΗ ΑΠΑΓΟΡΕΥΣΗ: Το γκρέιπφρουτ αυξάνει σημαντικά τα επίπεδα αμιωδαρόνης και τον κίνδυνο αρρυθμιών.",
            "recommendation": "Απαγορεύεται αυστηρά η κατανάλωση γκρέιπφρουτ.",
        }
    ],
    "ticagrelor": [
        {
            "food": "Γκρέιπφρουτ (Χυμός & Φρούτο)",
            "severity": "moderate",
            "description": "Το γκρέιπφρουτ μπορεί να αυξήσει τα επίπεδα τικαγρελόρης και τον κίνδυνο αιμορραγίας.",
            "recommendation": "Αποφύγετε την τακτική κατανάλωση γκρέιπφρουτ.",
        }
    ],
    "rivaroxaban": [
        {
            "food": "Γκρέιπφρουτ & Αλκοόλ",
            "severity": "moderate",
            "description": "Το γκρέιπφρουτ και το αλκοόλ αυξάνουν τον κίνδυνο αιμορραγίας.",
            "recommendation": "Αποφύγετε το γκρέιπφρουτ και περιορίστε το αλκοόλ.",
        }
    ],
    "apixaban": [
        {
            "food": "Γκρέιπφρουτ & Αλκοόλ",
            "severity": "moderate",
            "description": "Ενδέχεται να αυξηθεί ο κίνδυνος αιμορραγίας.",
            "recommendation": "Αποφύγετε το γκρέιπφρουτ και την υπερβολική κατανάλωση αλκοόλ.",
        }
    ],
    "amlodipine": [
        {
            "food": "Γκρέιπφρουτ (Χυμός & Φρούτο)",
            "severity": "moderate",
            "description": "Μπορεί να ενισχύσει ελαφρά την υποτασική δράση της αμλοδιπίνης.",
            "recommendation": "Αποφύγετε μεγάλες ποσότητες χυμού γκρέιπφρουτ.",
        }
    ],
    "acenocoumarol": [
        {
            "food": "Τρόφιμα πλούσια σε Βιταμίνη Κ (Σπανάκι, Μπρόκολο, Λάχανο) & Αλκοόλ",
            "severity": "major",
            "description": "Οι απότομες αλλαγές στη βιταμίνη Κ απορρυθμίζουν το INR, ενώ το αλκοόλ αυξάνει τον κίνδυνο αιμορραγίας.",
            "recommendation": "Διατηρήστε σταθερή εβδομαδιαία πρόσληψη πράσινων λαχανικών και αποφύγετε το αλκοόλ.",
        }
    ],
    "metformin": [
        {
            "food": "Αλκοόλ",
            "severity": "major",
            "description": "ΡΗΤΗ ΑΠΑΓΟΡΕΥΣΗ ΥΠΕΡΒΟΛΙΚΟΥ ΑΛΚΟΟΛ: Αυξάνει τον κίνδυνο γαλακτικής οξέωσης και υπογλυκαιμίας.",
            "recommendation": "Αποφύγετε το αλκοόλ, ειδικά σε νηστεία.",
        }
    ],
    "levothyroxine": [
        {
            "food": "Καφές, Γαλακτοκομικά & Σόγια",
            "severity": "moderate",
            "description": "Μειώνουν σημαντικά την απορρόφηση της λεβοθυροξίνης.",
            "recommendation": "Λήψη με νερό και άδειο στομάχι, τουλάχιστον 30-60 λεπτά πριν τον καφέ ή το πρωινό.",
        }
    ],
    "ciprofloxacin": [
        {
            "food": "Γαλακτοκομικά (Γάλα, Γιαούρτι, Τυρί)",
            "severity": "moderate",
            "description": "Το ασβέστιο των γαλακτοκομικών εμποδίζει την απορρόφηση του αντιβιοτικού.",
            "recommendation": "Λήψη με διαφορά τουλάχιστον 2 ωρών πριν ή 4 ωρών μετά από γαλακτοκομικά.",
        }
    ],
    "ibuprofen": [
        {
            "food": "Αλκοόλ",
            "severity": "moderate",
            "description": "Συνδυασμός ΜΣΑΦ με αλκοόλ αυξάνει τον κίνδυνο γαστρικού έλκους και αιμορραγίας.",
            "recommendation": "Αποφύγετε το αλκοόλ και λαμβάνετε μετά το φαγητό.",
        }
    ],
    "diclofenac": [
        {
            "food": "Αλκοόλ",
            "severity": "moderate",
            "description": "Αυξημένος κίνδυνος γαστρεντερικής αιμορραγίας και ηπατικής επιβάρυνσης.",
            "recommendation": "Αποφύγετε το αλκοόλ κατά τη διάρκεια της αγωγής.",
        }
    ],
    "spironolactone": [
        {
            "food": "Υποκατάστατα άλατος (Κάλιο) & Υπερβολικές Μπανάνες/Πορτοκάλια",
            "severity": "moderate",
            "description": "Κίνδυνος υπερκαλιαιμίας λόγω κατακράτησης καλίου.",
            "recommendation": "Αποφύγετε υποκατάστατα άλατος με κάλιο.",
        }
    ],
    "ramipril": [
        {
            "food": "Υποκατάστατα άλατος (Κάλιο)",
            "severity": "moderate",
            "description": "Πιθανή αύξηση καλίου αίματος.",
            "recommendation": "Αποφύγετε υποκατάστατα άλατος πλούσια σε κάλιο.",
        }
    ],
}


# ------------------------------------------------------------------
# Drug Lookup (Local Dictionary -> SQLite Cache -> Online RxNorm / openFDA)
# ------------------------------------------------------------------
def _strip_strength_suffix(name: str) -> str:
    """Extract base brand token from e.g. 'Brilique 90mg' or 'Brilique 60mgr' -> 'brilique'."""
    cleaned = re.sub(
        r"\b\d+(?:[.,/+]\d+)*\s*(?:mgr|mg|mcg|g|ml|iu|%|μg|μγ|tabs?|caps?|tbl)?\b",
        "",
        name,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\b(?:mgr|mg|mcg|ml|iu|tabs?|caps?|tbl)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[^a-zA-Zα-ωΑ-Ωάέήίόύώΐΰ\-\s]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def lookup_drug_local(query: str) -> dict | None:
    q_full = (query or "").strip().lower()
    q_base = _strip_strength_suffix(query)
    candidates = [q_full, q_base]
    tokens = q_base.split()
    if len(tokens) >= 2:
        candidates.append(f"{tokens[0]} {tokens[1]}")
    if tokens:
        candidates.append(tokens[0])

    for key in candidates:
        if key and key in COMMON_GREEK_DRUGS:
            entry = COMMON_GREEK_DRUGS[key]
            return {
                "brand_name": query.strip(),
                "drug_class": entry["drug_class"],
                "ingredients": [dict(i) for i in entry["ingredients"]],
                "source": "Τοπικό Λεξικό",
            }
    for key in candidates:
        if not key:
            continue
        cached = database.get_cached_drug(key)
        if cached:
            return cached
    return None


def _http_get_json(url: str, timeout: float = 6.0) -> dict | None:
    req = urllib.request.Request(url, headers={"User-Agent": "Pharmopheleia/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def lookup_drug_online(query: str) -> dict | None:
    """Search local dictionary, cache, then NLM RxNorm & openFDA APIs."""
    local = lookup_drug_local(query)
    if local:
        return local

    q_base = _strip_strength_suffix(query) or (query or "").strip()
    if not q_base:
        return None

    encoded = urllib.parse.quote(q_base)
    ingredients: list[dict] = []
    drug_class = ""
    source = ""

    # 1. Try NLM RxNorm API
    try:
        rx_url = f"https://rxnav.nlm.nih.gov/REST/drugs.json?name={encoded}"
        data = _http_get_json(rx_url)
        groups = (data or {}).get("drugGroup", {}).get("conceptGroup", [])
        seen_names = set()
        for grp in groups:
            for prop in grp.get("conceptProperties", []) or []:
                syn = prop.get("name", "")
                rxcui = prop.get("rxcui", "")
                # Parse simple ingredient name if possible
                m = re.match(r"^([A-Za-z\- ]+?)\s+(\d+(?:\.\d+)?)\s*(MG|MCG|G|ML)", syn, re.IGNORECASE)
                if m:
                    ing_name = m.group(1).strip().title()
                    strength = m.group(2)
                    unit = m.group(3).lower()
                    if ing_name.lower() not in seen_names:
                        seen_names.add(ing_name.lower())
                        ingredients.append(
                            {
                                "name_en": ing_name,
                                "name_el": "",
                                "strength": strength,
                                "unit": unit,
                                "rxcui": rxcui,
                                "drug_class": "",
                            }
                        )
                        if len(ingredients) >= 3:
                            break
            if ingredients:
                source = "NLM RxNorm"
                break
    except Exception:
        pass

    # 2. Fallback to openFDA NDC API
    if not ingredients:
        try:
            fda_url = f"https://api.fda.gov/drug/ndc.json?search=brand_name:{encoded}+OR+generic_name:{encoded}&limit=1"
            data = _http_get_json(fda_url)
            results = (data or {}).get("results", [])
            if results:
                item = results[0]
                classes = item.get("pharm_class", []) or []
                if classes:
                    drug_class = classes[0].split("[")[0].strip()
                for act in item.get("active_ingredients", []) or []:
                    ing_name = (act.get("name") or "").strip().title()
                    raw_str = (act.get("strength") or "").strip()
                    m = re.match(r"(\d+(?:\.\d+)?)\s*([a-zA-Z]+)", raw_str)
                    strength = m.group(1) if m else raw_str
                    unit = m.group(2).lower() if m else "mg"
                    if ing_name:
                        ingredients.append(
                            {
                                "name_en": ing_name,
                                "name_el": "",
                                "strength": strength,
                                "unit": unit,
                                "drug_class": drug_class,
                            }
                        )
                if ingredients:
                    source = "openFDA"
        except Exception:
            pass

    if ingredients:
        database.save_cached_drug(query.strip(), ingredients, drug_class=drug_class, source=source or "online")
        return {
            "brand_name": query.strip(),
            "drug_class": drug_class,
            "ingredients": ingredients,
            "source": source or "Online",
        }
    return None


# ------------------------------------------------------------------
# Safety Engine: Allergies, Duplicates & Drug-Drug Interactions
# ------------------------------------------------------------------
def check_allergy_conflicts(
    patient_id: int,
    brand_name: str,
    ingredients: list[dict],
    drug_class: str = "",
) -> list[dict]:
    """Return list of matching allergy alerts for the given patient."""
    allergies = database.get_allergies(patient_id=patient_id)
    if not allergies:
        return []

    conflicts = []
    brand_low = (brand_name or "").strip().lower()
    ing_canons = {canonical_substance(i.get("name_en", "")) for i in (ingredients or []) if i.get("name_en")}
    ing_raws = {(i.get("name_en") or "").strip().lower() for i in (ingredients or [])} | {
        (i.get("name_el") or "").strip().lower() for i in (ingredients or [])
    }
    classes = {(i.get("drug_class") or "").strip().lower() for i in (ingredients or []) if i.get("drug_class")}
    if drug_class:
        classes.add(drug_class.strip().lower())

    for al in allergies:
        t_type = al["target_type"]
        t_name = (al["target_name"] or "").strip()
        t_low = t_name.lower()
        t_canon = canonical_substance(t_name)

        matched = False
        reason = ""
        if t_type == "substance":
            if t_canon in ing_canons or t_low in ing_raws or (t_low and t_low in brand_low):
                matched = True
                reason = f"Αλλεργία στη δραστική ουσία «{t_name}»"
        elif t_type == "class":
            if any(t_low in cls or cls in t_low for cls in classes if cls):
                matched = True
                reason = f"Αλλεργία στην κατηγορία «{t_name}»"
        elif t_type == "brand":
            if t_low and (t_low in brand_low or brand_low in t_low):
                matched = True
                reason = f"Αλλεργία στο σκεύασμα/έκδοχο «{t_name}»"

        if matched:
            conflicts.append(
                {
                    "allergy": al,
                    "severity": al["severity"],
                    "reason": reason,
                    "reaction_notes": al.get("reaction_notes", ""),
                }
            )
    return conflicts


def check_duplicate_ingredients(
    patient_id: int,
    ingredients: list[dict],
    exclude_med_id: int | None = None,
) -> list[dict]:
    """Warn if another active medication of the same patient shares an active ingredient."""
    if not ingredients:
        return []
    new_canons = {canonical_substance(i.get("name_en", "")): i.get("name_en", "") for i in ingredients if i.get("name_en")}
    if not new_canons:
        return []

    duplicates = []
    for med in database.get_all_medications(patient_id=patient_id):
        med_id, med_name = med[0], med[1]
        is_act = bool(med[23]) if len(med) > 23 else True
        if not is_act:
            continue
        if exclude_med_id is not None and med_id == exclude_med_id:
            continue
        existing_ings = database.get_medication_ingredients(med_id)
        for ex in existing_ings:
            c_ex = canonical_substance(ex["name_en"])
            if c_ex in new_canons:
                duplicates.append(
                    {
                        "ingredient": ex["name_en"],
                        "other_med_id": med_id,
                        "other_med_name": med_name,
                    }
                )
    return duplicates


def _get_ddinter_db_path() -> str | None:
    candidates = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidates.append(os.path.join(sys._MEIPASS, "assets", "ddinter.db"))
    here = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(here, "assets", "ddinter.db"))
    candidates.append(os.path.join(os.path.dirname(here), "assets", "ddinter.db"))
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def _lookup_ddinter_db(canon_a: str, canon_b: str) -> dict | None:
    db_path = _get_ddinter_db_path()
    if not db_path:
        return None
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        c = conn.cursor()
        c.execute("SELECT id FROM drugs WHERE name = ?", (canon_a.lower(),))
        ra = c.fetchone()
        c.execute("SELECT id FROM drugs WHERE name = ?", (canon_b.lower(),))
        rb = c.fetchone()
        if not ra or not rb:
            conn.close()
            return None
        ia, ib = min(ra[0], rb[0]), max(ra[0], rb[0])
        c.execute("SELECT level FROM ddi WHERE a_id = ? AND b_id = ?", (ia, ib))
        r = c.fetchone()
        conn.close()
        if not r:
            return None
        lvl = r[0]
        if lvl == 3:
            return {
                "severity": "major",
                "description": f"Σημαντική αλληλεπίδραση (DDInter 2.0) μεταξύ {canon_a.title()} και {canon_b.title()}.",
                "recommendation": "Αποφύγετε τη συγχορήγηση ή επικοινωνήστε άμεσα με τον θεράποντα ιατρό.",
            }
        if lvl == 2:
            return {
                "severity": "moderate",
                "description": f"Μέτρια αλληλεπίδραση (DDInter 2.0) μεταξύ {canon_a.title()} και {canon_b.title()}.",
                "recommendation": "Απαιτείται ιατρική παρακολούθηση ή πιθανή προσαρμογή δόσης/ώρας λήψης.",
            }
        return {
            "severity": "minor",
            "description": f"Ήπια αλληλεπίδραση (DDInter 2.0) μεταξύ {canon_a.title()} και {canon_b.title()}.",
            "recommendation": "Χαμηλός κίνδυνος — ενημερώστε τον ιατρό ή φαρμακοποιό σας.",
        }
    except Exception:
        return None


COMMON_DRUG_CLASSES: list[str] = [
    "Πενικιλίνες",
    "Κεφαλοσπορίνες",
    "Μακρολίδες",
    "Κινολόνες",
    "Σουλφοναμίδες",
    "ΜΣΑΦ (Μη Στεροειδή Αντιφλεγμονώδη)",
    "Σαλικυλικά",
    "Στατίνες",
    "Β-αναστολείς",
    "Αναστολείς ΜΕΑ (ACEi)",
    "Αντιπηκτικά",
    "Αντιαιμοπεταλιακά",
    "Γαστροπροστασία (PPI)",
    "Διουρητικά",
    "Κορτικοστεροειδή",
    "Αντιισταμινικά",
]

COMMON_FOOD_ALLERGENS: list[str] = [
    "Γκρέιπφρουτ",
    "Γαλακτοκομικά / Λακτόζη",
    "Ξηροί καρποί",
    "Φιστίκια",
    "Αυγό",
    "Ψάρι",
    "Οστρακοειδή / Θαλασσινά",
    "Σόγια",
    "Γλουτένη / Σιτάρι",
    "Σουσάμι",
    "Αλκοόλ",
    "Καφές / Καφεΐνη",
    "Τρόφιμα πλούσια σε Βιταμίνη Κ (Σπανάκι, Μπρόκολο)",
    "Υποκατάστατα άλατος (Κάλιο)",
    "Χρωστικές / Συντηρητικά",
]


def search_allergy_targets(query: str, target_type: str = "substance", limit: int = 12) -> list[dict]:
    """Search local DB (ddinter.db + Greek dictionary + active_ingredients) for allergy autocomplete."""
    q = (query or "").strip().lower()
    results: list[dict] = []
    seen: set[str] = set()

    if target_type == "class":
        for cls in COMMON_DRUG_CLASSES:
            if not q or q in cls.lower():
                results.append({"value": cls, "label": cls, "sub": "Φαρμακευτική Ομάδα"})
                if len(results) >= limit:
                    break
        return results

    if target_type == "food":
        for fd in COMMON_FOOD_ALLERGENS:
            if not q or q in fd.lower():
                results.append({"value": fd, "label": fd, "sub": "Τρόφιμο / Διατροφή"})
                if len(results) >= limit:
                    break
        return results

    if target_type == "brand":
        for brand, entry in COMMON_GREEK_DRUGS.items():
            if not q or q in brand.lower():
                b_title = brand.title()
                if b_title.lower() not in seen:
                    seen.add(b_title.lower())
                    ings = ", ".join(i["name_en"] for i in entry["ingredients"])
                    results.append({"value": b_title, "label": b_title, "sub": f"{entry['drug_class']} ({ings})"})
                    if len(results) >= limit:
                        break
        return results

    # target_type == "substance":
    # 1. Greek/English dictionary & aliases first
    en_to_el: dict[str, str] = {}
    for k, v in SUBSTANCE_ALIASES.items():
        if any("\u0370" <= ch <= "\u03ff" or "\u1f00" <= ch <= "\u1fff" for ch in k):
            en_to_el.setdefault(v.lower(), k.title())

    for entry in COMMON_GREEK_DRUGS.values():
        for ing in entry["ingredients"]:
            en = ing["name_en"]
            el = ing.get("name_el", "") or en_to_el.get(en.lower(), "")
            if en.lower() in seen:
                continue
            if not q or q in en.lower() or (el and q in el.lower()):
                seen.add(en.lower())
                lbl = f"{en} ({el})" if el else en
                results.append({"value": en, "label": lbl, "sub": ing.get("drug_class", "") or "Δραστική Ουσία"})

    # 2. User's active_ingredients table
    for ai in database.get_all_active_ingredients():
        en = ai["name_en"]
        el = ai.get("name_el", "")
        if en.lower() in seen:
            continue
        if not q or q in en.lower() or (el and q in el.lower()):
            seen.add(en.lower())
            lbl = f"{en} ({el})" if el else en
            results.append({"value": en, "label": lbl, "sub": ai.get("drug_class", "") or "Καταχωρημένη ουσία"})

    # 3. Full DDInter 2.0 SQLite drugs table (1,902+ substances)
    if len(results) < limit:
        db_path = _get_ddinter_db_path()
        if db_path:
            try:
                conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
                c = conn.cursor()
                if q:
                    c.execute(
                        "SELECT name FROM drugs WHERE name LIKE ? ORDER BY CASE WHEN name LIKE ? THEN 0 ELSE 1 END, LENGTH(name) ASC LIMIT ?",
                        (f"%{q}%", f"{q}%", limit * 2),
                    )
                else:
                    c.execute("SELECT name FROM drugs ORDER BY name ASC LIMIT ?", (limit,))
                for (dname,) in c.fetchall():
                    if dname.lower() not in seen:
                        seen.add(dname.lower())
                        el = en_to_el.get(dname.lower(), "")
                        t_name = dname.title()
                        lbl = f"{t_name} ({el})" if el else t_name
                        results.append({"value": t_name, "label": lbl, "sub": "Βάση DDInter 2.0"})
                        if len(results) >= limit:
                            break
                conn.close()
            except Exception:
                pass

    return results[:limit]


def search_med_catalog(query: str, limit: int = 12) -> list[dict]:
    """Search local Greek drug dictionary, med_catalog_cache, and ddinter.db for medication autocomplete."""
    q = (query or "").strip().lower()
    results: list[dict] = []
    seen: set[str] = set()

    # 1. Common Greek brand dictionary (match by brand name or active ingredient)
    for brand, entry in COMMON_GREEK_DRUGS.items():
        ings = entry["ingredients"]
        ing_match = any(
            q in (i.get("name_en") or "").lower() or q in (i.get("name_el") or "").lower()
            for i in ings
        )
        if not q or q in brand.lower() or ing_match:
            b_title = brand.title()
            if b_title.lower() not in seen:
                seen.add(b_title.lower())
                ing_summary = ", ".join(
                    f"{i['name_en']} {i.get('strength', '')}{i.get('unit', '')}".strip()
                    for i in ings
                )
                results.append(
                    {
                        "name": b_title,
                        "drug_class": entry["drug_class"],
                        "ingredients": [dict(i) for i in ings],
                        "sub": f"{entry['drug_class']} • {ing_summary}",
                        "source": "Ελληνικό Λεξικό",
                    }
                )
                if len(results) >= limit:
                    return results

    # 2. Cached online lookups
    try:
        conn = sqlite3.connect(database.DB_NAME)
        c = conn.cursor()
        if q:
            c.execute(
                "SELECT brand_name, ingredients_json, drug_class FROM med_catalog_cache WHERE LOWER(brand_name) LIKE ? LIMIT ?",
                (f"%{q}%", limit),
            )
        else:
            c.execute("SELECT brand_name, ingredients_json, drug_class FROM med_catalog_cache ORDER BY id DESC LIMIT ?", (limit,))
        for bname, ings_j, dcls in c.fetchall():
            if bname.lower() in seen:
                continue
            seen.add(bname.lower())
            try:
                ings = json.loads(ings_j)
            except Exception:
                ings = []
            ing_summary = ", ".join(i.get("name_en", "") for i in ings)
            results.append(
                {
                    "name": bname,
                    "drug_class": dcls or "Δισκίο",
                    "ingredients": ings,
                    "sub": f"{dcls or 'Cache'} • {ing_summary}".strip(" •"),
                    "source": "Cache",
                }
            )
            if len(results) >= limit:
                conn.close()
                return results
        conn.close()
    except Exception:
        pass

    # 3. DDInter 2.0 substances (useful for generic/active-substance medications)
    if q and len(results) < limit:
        db_path = _get_ddinter_db_path()
        if db_path:
            try:
                conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
                c = conn.cursor()
                c.execute(
                    "SELECT name FROM drugs WHERE name LIKE ? ORDER BY CASE WHEN name LIKE ? THEN 0 ELSE 1 END, LENGTH(name) ASC LIMIT ?",
                    (f"%{q}%", f"{q}%", limit),
                )
                for (dname,) in c.fetchall():
                    t_name = dname.title()
                    if t_name.lower() not in seen:
                        seen.add(t_name.lower())
                        results.append(
                            {
                                "name": t_name,
                                "drug_class": "Δισκίο",
                                "ingredients": [{"name_en": t_name, "name_el": "", "strength": "", "unit": "mg", "drug_class": ""}],
                                "sub": "Δραστική ουσία (DDInter 2.0)",
                                "source": "DDInter 2.0",
                            }
                        )
                        if len(results) >= limit:
                            break
                conn.close()
            except Exception:
                pass

    return results[:limit]


def fetch_openfda_interactions(query: str) -> dict | None:
    """Fetch official FDA drug label interaction & contraindication text from openFDA."""
    q_clean = _strip_strength_suffix(query) or (query or "").strip()
    if not q_clean:
        return None
    encoded = urllib.parse.quote(f'"{q_clean}"')
    url = (
        f"https://api.fda.gov/drug/label.json?search="
        f"openfda.generic_name:{encoded}+OR+openfda.brand_name:{encoded}&limit=1"
    )
    data = _http_get_json(url, timeout=8.0)
    results = (data or {}).get("results", [])
    if not results:
        return None
    item = results[0]
    openfda = item.get("openfda", {}) or {}
    brand = ", ".join(openfda.get("brand_name", [])[:2]) or query.strip()
    generic = ", ".join(openfda.get("generic_name", [])[:2]) or q_clean
    ddi_txt = "\n\n".join(item.get("drug_interactions", []) or [])
    contra_txt = "\n\n".join(item.get("contraindications", []) or [])
    warn_txt = "\n\n".join(item.get("warnings_and_cautions", []) or item.get("warnings", []) or [])
    return {
        "brand_name": brand,
        "generic_name": generic,
        "drug_interactions": ddi_txt.strip(),
        "contraindications": contra_txt.strip(),
        "warnings": warn_txt.strip(),
    }


def check_patient_interactions(
    patient_id: int,
    extra_med_name: str | None = None,
    extra_ingredients: list[dict] | None = None,
    exclude_med_id: int | None = None,
) -> list[dict]:
    """Check all pairs of active medications for a patient against the offline DDI dataset."""
    med_items: list[tuple[str, set[str]]] = []
    for med in database.get_all_medications(patient_id=patient_id):
        med_id = med[0]
        med_name = med[1]
        cond_status = med[22]
        is_act = bool(med[23]) if len(med) > 23 else True
        if not is_act:
            continue
        if exclude_med_id is not None and med_id == exclude_med_id:
            continue
        if cond_status == "Ολοκληρωμένη":
            continue
        ings = database.get_medication_ingredients(med_id)
        # Fallback: infer from local dictionary if user hasn't added ingredients manually yet
        if not ings:
            loc = lookup_drug_local(med_name)
            if loc:
                ings = loc["ingredients"]
        sub_set = {canonical_substance(i.get("name_en", "")) for i in ings if i.get("name_en")}
        if sub_set:
            med_items.append((med_name, sub_set))

    if extra_med_name and extra_ingredients is not None:
        sub_set = {canonical_substance(i.get("name_en", "")) for i in extra_ingredients if i.get("name_en")}
        if sub_set:
            med_items.append((extra_med_name, sub_set))

    alerts: list[dict] = []
    seen_pairs: set[tuple[str, str, str, str]] = set()
    for i in range(len(med_items)):
        name_a, subs_a = med_items[i]
        for j in range(i + 1, len(med_items)):
            name_b, subs_b = med_items[j]
            for sa in subs_a:
                for sb in subs_b:
                    if sa == sb:
                        continue
                    pair_key = frozenset({sa, sb})
                    ddi = DDINTER_MAP.get(pair_key) or _lookup_ddinter_db(sa, sb)
                    if ddi:
                        sig = tuple(sorted([name_a, name_b])) + tuple(sorted([sa, sb]))
                        if sig in seen_pairs:
                            continue
                        seen_pairs.add(sig)
                        alerts.append(
                            {
                                "med_a": name_a,
                                "med_b": name_b,
                                "substance_a": sa.title(),
                                "substance_b": sb.title(),
                                "severity": ddi["severity"],
                                "description": ddi["description"],
                                "recommendation": ddi["recommendation"],
                            }
                        )

    sev_rank = {"major": 0, "moderate": 1, "minor": 2}
    alerts.sort(key=lambda x: sev_rank.get(x["severity"], 9))
    return alerts


def check_patient_food_interactions(
    patient_id: int,
    extra_med_name: str | None = None,
    extra_ingredients: list[dict] | None = None,
    exclude_med_id: int | None = None,
) -> list[dict]:
    """Check active medications (and optional candidate medication) for food/beverage restrictions."""
    med_items: list[tuple[str, set[str]]] = []
    for med in database.get_all_medications(patient_id=patient_id):
        med_id, med_name, cond_status = med[0], med[1], med[22]
        is_act = bool(med[23]) if len(med) > 23 else True
        if not is_act:
            continue
        if exclude_med_id is not None and med_id == exclude_med_id:
            continue
        if cond_status == "Ολοκληρωμένη":
            continue
        ings = database.get_medication_ingredients(med_id)
        if not ings:
            loc = lookup_drug_local(med_name)
            if loc:
                ings = loc["ingredients"]
        sub_set = {canonical_substance(i.get("name_en", "")) for i in ings if i.get("name_en")}
        if sub_set:
            med_items.append((med_name, sub_set))

    if extra_med_name and extra_ingredients is not None:
        sub_set = {canonical_substance(i.get("name_en", "")) for i in extra_ingredients if i.get("name_en")}
        if sub_set:
            med_items.append((extra_med_name, sub_set))

    alerts: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    for med_name, subs in med_items:
        for sa in subs:
            for rule in FOOD_INTERACTIONS.get(sa, []):
                sig = (med_name, sa, rule["food"])
                if sig in seen:
                    continue
                seen.add(sig)
                alerts.append(
                    {
                        "med_name": med_name,
                        "substance": sa.title(),
                        "food": rule["food"],
                        "severity": rule["severity"],
                        "description": rule["description"],
                        "recommendation": rule["recommendation"],
                    }
                )
    sev_rank = {"major": 0, "moderate": 1, "minor": 2}
    alerts.sort(key=lambda x: sev_rank.get(x["severity"], 9))
    return alerts


def get_patient_safety_summary(patient_id: int) -> dict:
    """Compute overall safety status for a patient's active regimen."""
    meds = database.get_all_medications(patient_id=patient_id)
    allergy_conflicts = []
    seen_ingredients: dict[str, list[str]] = {}

    for med in meds:
        med_id, med_name = med[0], med[1]
        cond_status = med[22]
        is_act = bool(med[23]) if len(med) > 23 else True
        if not is_act or cond_status == "Ολοκληρωμένη":
            continue
        ings = database.get_medication_ingredients(med_id)
        if not ings:
            loc = lookup_drug_local(med_name)
            if loc:
                ings = loc["ingredients"]
        conflicts = check_allergy_conflicts(patient_id, med_name, ings)
        for c in conflicts:
            c["med_name"] = med_name
            allergy_conflicts.append(c)
        for i in ings:
            canon = canonical_substance(i.get("name_en", ""))
            if canon:
                seen_ingredients.setdefault(canon, []).append(med_name)

    duplicates = [
        {"ingredient": k.title(), "meds": v}
        for k, v in seen_ingredients.items()
        if len(v) > 1
    ]
    interactions = check_patient_interactions(patient_id)
    food_interactions = check_patient_food_interactions(patient_id)

    has_major = (
        any(i["severity"] == "major" for i in interactions)
        or any(c["severity"] == "Σοβαρή" for c in allergy_conflicts)
    )
    if allergy_conflicts or has_major:
        status = "danger"
    elif interactions or duplicates or food_interactions:
        status = "warning"
    else:
        status = "safe"

    return {
        "status": status,
        "allergy_conflicts": allergy_conflicts,
        "interactions": interactions,
        "food_interactions": food_interactions,
        "duplicates": duplicates,
    }
