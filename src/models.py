from dataclasses import dataclass, field


@dataclass
class Patient:
    id: int
    name: str
    birth_date: str = ""
    color_hex: str = "#10b981"
    notes: str = ""
    created_at: str = ""
    updated_at: str = ""


@dataclass
class Condition:
    id: int
    patient_id: int
    name: str
    is_chronic: bool = True
    start_date: str = ""
    duration_days: int | None = None
    end_date: str = ""
    status: str = "Ενεργή"  # 'Ενεργή' | 'Ολοκληρωμένη'
    notes: str = ""
    updated_at: str = ""


@dataclass
class ActiveIngredient:
    id: int
    name_en: str
    name_el: str = ""
    atc_code: str = ""
    rxcui: str = ""
    drug_class: str = ""


@dataclass
class MedicationIngredient:
    ingredient_id: int
    name_en: str
    name_el: str = ""
    strength: str = ""
    unit: str = "mg"
    drug_class: str = ""
    atc_code: str = ""
    rxcui: str = ""


@dataclass
class Allergy:
    id: int
    patient_id: int
    target_type: str  # 'substance' | 'class' | 'brand'
    target_name: str
    severity: str = "Μέτρια"  # 'Ήπια' | 'Μέτρια' | 'Σοβαρή'
    reaction_notes: str = ""
    diagnosed_date: str = ""
    ingredient_id: int | None = None
    updated_at: str = ""


@dataclass
class Medication:
    id: int
    name: str
    type: str
    pieces_per_box: int
    current_boxes: int
    current_pieces: float
    patient_id: int | None = None
    condition_id: int | None = None

    @property
    def total_pieces(self) -> float:
        return float(self.current_pieces) + (self.current_boxes * self.pieces_per_box)


@dataclass
class Dosage:
    med_id: int
    dosage_per_day: float
    dose_amount: float = 1.0
    schedule_times: list[str] = field(default_factory=lambda: ["Πρωί"])
    frequency_type: str = "daily"  # 'daily' | 'every_n_days' | 'weekdays'
    frequency_value: str = "1"     # '1', '2', ... or '0,2,4' (Mon=0..Sun=6)
    meal_relation: str = "Οποτεδήποτε"
