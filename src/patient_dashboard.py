import os
import tempfile
from datetime import date, datetime

import flet as ft

import calculations
import database
import pharma_kb

PATIENT_COLORS = [
    ("#10b981", "Σμαραγδί"),
    ("#3b82f6", "Μπλε"),
    ("#f59e0b", "Πορτοκαλί"),
    ("#a855f7", "Μωβ"),
    ("#ec4899", "Ροζ"),
    ("#06b6d4", "Κυανό"),
    ("#ef4444", "Κόκκινο"),
]


def _calc_age_str(birth_date_str: str) -> str:
    if not birth_date_str:
        return ""
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            bd = datetime.strptime(birth_date_str.strip(), fmt).date()
            today = date.today()
            age = today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))
            if 0 <= age <= 130:
                return f"{age} ετών ({bd.strftime('%d/%m/%Y')})"
        except ValueError:
            continue
    return birth_date_str


def open_patients_manager_dialog(app, colors: dict):
    """Open modal dialog to create, edit, or delete patient profiles."""
    SURFACE = colors["SURFACE"]
    SURFACE_ALT = colors["SURFACE_ALT"]
    BORDER_COLOR = colors["BORDER_COLOR"]
    PRIMARY_DARK = colors["PRIMARY_DARK"]
    PRIMARY_LIGHT = colors["PRIMARY_LIGHT"]
    TEXT_PRIMARY = colors["TEXT_PRIMARY"]
    TEXT_SECONDARY = colors["TEXT_SECONDARY"]
    RED = colors["RED"]

    list_col = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO)

    def open_patient_form(patient: dict | None = None):
        is_edit = patient is not None
        name_tf = ft.TextField(
            label="Ονοματεπώνυμο",
            value=patient["name"] if is_edit else "",
            autofocus=True,
            border=ft.OutlineInputBorder(border_radius=8),
        )
        bd_tf = ft.TextField(
            label="Ημ/νία Γέννησης (YYYY-MM-DD, προαιρετικό)",
            value=patient["birth_date"] if is_edit else "",
            hint_text="π.χ. 1965-04-12",
            border=ft.OutlineInputBorder(border_radius=8),
        )
        notes_tf = ft.TextField(
            label="Ιατρικές σημειώσεις / Τηλέφωνο ιατρού",
            value=patient["notes"] if is_edit else "",
            multiline=True,
            min_lines=2,
            max_lines=3,
            border=ft.OutlineInputBorder(border_radius=8),
        )
        selected_color = patient["color_hex"] if is_edit else PATIENT_COLORS[0][0]
        color_dd = ft.Dropdown(
            label="Χρωματική Ετικέτα",
            value=selected_color if any(c[0] == selected_color for c in PATIENT_COLORS) else PATIENT_COLORS[0][0],
            border=ft.OutlineInputBorder(border_radius=8),
            options=[ft.dropdown.Option(hex_c, lbl) for hex_c, lbl in PATIENT_COLORS],
        )

        def save_p(ev):
            nm = (name_tf.value or "").strip()
            if not nm:
                app.show_warning("Εισάγετε όνομα ασθενή.")
                return
            if is_edit:
                database.update_patient(patient["id"], nm, bd_tf.value or "", color_dd.value or "#10b981", notes_tf.value or "")
                app.show_success(f"Ενημερώθηκε ο ασθενής «{nm}».")
            else:
                new_id = database.add_patient(nm, bd_tf.value or "", color_dd.value or "#10b981", notes_tf.value or "")
                app.set_active_patient(new_id, refresh_ui=False)
                app.show_success(f"Προστέθηκε ο ασθενής «{nm}».")
            app.page.pop_dialog()
            app.refresh_patient_switcher()
            app._render_current_tab()

        def del_p(ev):
            if database.delete_patient(patient["id"]):
                if app.active_patient_id == patient["id"]:
                    app.set_active_patient(None, refresh_ui=False)
                app.page.pop_dialog()
                app.refresh_patient_switcher()
                app._render_current_tab()
                app.show_success(f"Διαγράφηκε ο ασθενής «{patient['name']}».")
            else:
                app.show_warning("Πρέπει να υπάρχει τουλάχιστον ένας ασθενής.")

        actions = [
            ft.TextButton(content="Αποθήκευση", on_click=save_p),
            ft.TextButton(content="Ακύρωση", on_click=lambda ev: app.close_dialog()),
        ]
        if is_edit and len(database.get_all_patients()) > 1:
            actions.insert(0, ft.TextButton(content="Διαγραφή", style=ft.ButtonStyle(color=RED), on_click=del_p))

        app.page.pop_dialog()
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Επεξεργασία Ασθενή" if is_edit else "Νέος Ασθενής", weight=ft.FontWeight.BOLD),
            bgcolor=SURFACE,
            content=ft.Column(tight=True, spacing=10, width=380, controls=[name_tf, bd_tf, color_dd, notes_tf]),
            actions=actions,
        )
        app.page.show_dialog(dlg)

    def rebuild_list():
        list_col.controls.clear()
        for p in database.get_all_patients():
            age_txt = _calc_age_str(p["birth_date"])
            list_col.controls.append(
                ft.Container(
                    bgcolor=SURFACE_ALT,
                    border=ft.Border.all(1, BORDER_COLOR),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Row(
                                spacing=10,
                                expand=True,
                                controls=[
                                    ft.Container(width=14, height=14, border_radius=7, bgcolor=p["color_hex"]),
                                    ft.Column(
                                        spacing=1,
                                        expand=True,
                                        controls=[
                                            ft.Text(p["name"], size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                            ft.Text(
                                                age_txt or (p["notes"][:40] if p["notes"] else "Χωρίς επιπλέον στοιχεία"),
                                                size=11,
                                                color=TEXT_SECONDARY,
                                                max_lines=1,
                                                overflow=ft.TextOverflow.ELLIPSIS,
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                            ft.Row(
                                spacing=2,
                                controls=[
                                    ft.IconButton(
                                        icon=ft.Icons.CHECK_CIRCLE_OUTLINE_ROUNDED,
                                        icon_color=PRIMARY_LIGHT,
                                        tooltip="Επιλογή ενεργού",
                                        on_click=lambda ev, pid=p["id"]: (
                                            app.set_active_patient(pid, refresh_ui=True),
                                            app.close_dialog(),
                                        ),
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.EDIT_ROUNDED,
                                        icon_color=TEXT_PRIMARY,
                                        tooltip="Επεξεργασία",
                                        on_click=lambda ev, pat=p: open_patient_form(pat),
                                    ),
                                ],
                            ),
                        ],
                    ),
                )
            )

    rebuild_list()
    dlg = ft.AlertDialog(
        modal=True,
        title=ft.Text("Διαχείριση Ασθενών / Οικογένειας", weight=ft.FontWeight.BOLD),
        bgcolor=SURFACE,
        content=ft.Container(width=420, height=320, content=list_col),
        actions=[
            ft.Button(
                content="Νέος Ασθενής",
                icon=ft.Icons.PERSON_ADD_ROUNDED,
                bgcolor=PRIMARY_DARK,
                color="#ffffff",
                on_click=lambda ev: open_patient_form(None),
            ),
            ft.TextButton(content="Κλείσιμο", on_click=lambda ev: app.close_dialog()),
        ],
    )
    app.page.show_dialog(dlg)


def open_condition_dialog(app, patient_id: int, colors: dict, cond: dict | None = None):
    """Add or edit a chronic or finite medical condition for a patient."""
    is_edit = cond is not None
    SURFACE = colors["SURFACE"]
    RED = colors["RED"]

    name_tf = ft.TextField(
        label="Όνομα Πάθησης / Ένδειξης",
        hint_text="π.χ. Αρτηριακή Υπέρταση ή Ωτίτιδα",
        value=cond["name"] if is_edit else "",
        autofocus=True,
        border=ft.OutlineInputBorder(border_radius=8),
    )
    is_chronic_sw = ft.Switch(
        label="Χρόνια / Συνεχής πάθηση (χωρίς ημερομηνία λήξης)",
        value=cond["is_chronic"] if is_edit else True,
    )
    start_tf = ft.TextField(
        label="Ημερομηνία Έναρξης (YYYY-MM-DD)",
        value=(cond["start_date"] if is_edit and cond["start_date"] else date.today().strftime("%Y-%m-%d")),
        visible=not is_chronic_sw.value,
        border=ft.OutlineInputBorder(border_radius=8),
    )
    dur_tf = ft.TextField(
        label="Διάρκεια (ημέρες)",
        value=str(cond["duration_days"] or 7) if is_edit else "7",
        keyboard_type=ft.KeyboardType.NUMBER,
        visible=not is_chronic_sw.value,
        border=ft.OutlineInputBorder(border_radius=8),
    )
    notes_tf = ft.TextField(
        label="Σημειώσεις (προαιρετικό)",
        value=cond["notes"] if is_edit else "",
        multiline=True,
        min_lines=2,
        max_lines=3,
        border=ft.OutlineInputBorder(border_radius=8),
    )

    def on_sw_change(ev):
        finite = not is_chronic_sw.value
        start_tf.visible = finite
        dur_tf.visible = finite
        app.page.update()

    is_chronic_sw.on_change = on_sw_change

    def save_c(ev):
        nm = (name_tf.value or "").strip()
        if not nm:
            app.show_warning("Εισάγετε όνομα πάθησης.")
            return
        chronic = bool(is_chronic_sw.value)
        dur_val = None
        start_val = (start_tf.value or "").strip()
        if not chronic:
            try:
                datetime.strptime(start_val, "%Y-%m-%d")
            except ValueError:
                app.show_error("Μη έγκυρη ημερομηνία έναρξης (YYYY-MM-DD).")
                return
            try:
                dur_val = max(1, int(dur_tf.value or 7))
            except ValueError:
                app.show_error("Εισάγετε έγκυρο αριθμό ημερών διάρκειας.")
                return

        if is_edit:
            database.update_condition(cond["id"], nm, chronic, start_val, dur_val, notes=notes_tf.value or "")
            app.show_success(f"Ενημερώθηκε η πάθηση «{nm}».")
        else:
            database.add_condition(patient_id, nm, chronic, start_val, dur_val, notes=notes_tf.value or "")
            app.show_success(f"Προστέθηκε η πάθηση «{nm}».")
        app.page.pop_dialog()
        app._render_current_tab()

    def del_c(ev):
        database.delete_condition(cond["id"])
        app.page.pop_dialog()
        app._render_current_tab()
        app.show_success("Η πάθηση διαγράφηκε.")

    actions = [
        ft.TextButton(content="Αποθήκευση", on_click=save_c),
        ft.TextButton(content="Ακύρωση", on_click=lambda ev: app.close_dialog()),
    ]
    if is_edit:
        actions.insert(0, ft.TextButton(content="Διαγραφή", style=ft.ButtonStyle(color=RED), on_click=del_c))

    dlg = ft.AlertDialog(
        modal=True,
        title=ft.Text("Επεξεργασία Πάθησης" if is_edit else "Νέα Πάθηση", weight=ft.FontWeight.BOLD),
        bgcolor=SURFACE,
        content=ft.Column(tight=True, spacing=10, width=390, controls=[name_tf, is_chronic_sw, start_tf, dur_tf, notes_tf]),
        actions=actions,
    )
    app.page.show_dialog(dlg)


ALLERGY_TYPE_LABELS = {
    "substance": "Δραστική Ουσία",
    "class": "Φαρμακευτική Ομάδα",
    "brand": "Σκεύασμα / Έκδοχο",
    "food": "Τρόφιμο / Διατροφή",
}


def open_allergy_dialog(app, patient_id: int, colors: dict):
    """Add a new allergy (substance / drug class / brand / food) with live DB autocomplete."""
    SURFACE = colors["SURFACE"]
    SURFACE_ALT = colors["SURFACE_ALT"]
    BORDER_COLOR = colors["BORDER_COLOR"]
    PRIMARY_LIGHT = colors["PRIMARY_LIGHT"]
    TEXT_PRIMARY = colors["TEXT_PRIMARY"]
    TEXT_SECONDARY = colors["TEXT_SECONDARY"]

    type_dd = ft.Dropdown(
        label="Είδος Αλλεργίας",
        value="substance",
        border=ft.OutlineInputBorder(border_radius=8),
        options=[
            ft.dropdown.Option("substance", "Δραστική Ουσία (π.χ. Amoxicillin)"),
            ft.dropdown.Option("class", "Φαρμακευτική Ομάδα (π.χ. Πενικιλίνες, ΜΣΑΦ)"),
            ft.dropdown.Option("brand", "Σκεύασμα / Έκδοχο (π.χ. Λακτόζη)"),
            ft.dropdown.Option("food", "Τρόφιμο / Διατροφικό Στοιχείο (π.χ. Γκρέιπφρουτ)"),
        ],
    )
    target_tf = ft.TextField(
        label="Αναζήτηση / Όνομα Ουσίας, Τροφίμου ή Ομάδας",
        hint_text="Πληκτρολογήστε για αναζήτηση στη βάση (π.χ. amox ή γκρέιπ)...",
        autofocus=True,
        border=ft.OutlineInputBorder(border_radius=8),
    )
    suggestions_col = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO)
    suggestions_box = ft.Container(
        bgcolor=SURFACE_ALT,
        border=ft.Border.all(1, BORDER_COLOR),
        border_radius=8,
        padding=6,
        height=125,
        content=suggestions_col,
    )

    def refresh_suggestions(ev=None):
        suggestions_col.controls.clear()
        matches = pharma_kb.search_allergy_targets(target_tf.value or "", type_dd.value or "substance", limit=10)
        if not matches:
            suggestions_col.controls.append(
                ft.Text("Δεν βρέθηκαν προτάσεις — μπορείτε να αποθηκεύσετε ελεύθερο κείμενο.", size=11, color=TEXT_SECONDARY)
            )
        else:
            for item in matches:
                suggestions_col.controls.append(
                    ft.Container(
                        bgcolor=SURFACE,
                        border=ft.Border.all(1, BORDER_COLOR),
                        border_radius=6,
                        padding=ft.Padding.symmetric(horizontal=8, vertical=5),
                        on_click=lambda e2, val=item["value"]: (
                            setattr(target_tf, "value", val),
                            app.page.update(),
                        ),
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(item["label"], size=12, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY, expand=True),
                                ft.Text(item["sub"], size=10, color=PRIMARY_LIGHT),
                            ],
                        ),
                    )
                )
        if ev is not None:
            app.page.update()

    target_tf.on_change = refresh_suggestions
    type_dd.on_change = refresh_suggestions
    refresh_suggestions()

    sev_dd = ft.Dropdown(
        label="Βαρύτητα",
        value="Μέτρια",
        border=ft.OutlineInputBorder(border_radius=8),
        options=[
            ft.dropdown.Option("Ήπια", "Ήπια (π.χ. εξάνθημα)"),
            ft.dropdown.Option("Μέτρια", "Μέτρια"),
            ft.dropdown.Option("Σοβαρή", "Σοβαρή / Απειλητική (Αναφυλαξία)"),
        ],
    )
    notes_tf = ft.TextField(
        label="Περιγραφή αντίδρασης (προαιρετικό)",
        border=ft.OutlineInputBorder(border_radius=8),
    )
    date_tf = ft.TextField(
        label="Ημ/νία διάγνωσης (προαιρετικό)",
        hint_text="YYYY-MM-DD",
        border=ft.OutlineInputBorder(border_radius=8),
    )

    def save_a(ev):
        tname = (target_tf.value or "").strip()
        if not tname:
            app.show_warning("Εισάγετε το αλλεργιογόνο.")
            return
        database.add_allergy(
            patient_id=patient_id,
            target_type=type_dd.value or "substance",
            target_name=tname,
            severity=sev_dd.value or "Μέτρια",
            reaction_notes=notes_tf.value or "",
            diagnosed_date=date_tf.value or "",
        )
        app.page.pop_dialog()
        app._render_current_tab()
        app.show_success(f"Καταχωρήθηκε αλλεργία: {tname}")

    dlg = ft.AlertDialog(
        modal=True,
        title=ft.Text("Καταχώριση Αλλεργίας", weight=ft.FontWeight.BOLD),
        bgcolor=SURFACE,
        content=ft.Column(
            tight=True,
            spacing=8,
            width=420,
            scroll=ft.ScrollMode.AUTO,
            controls=[type_dd, target_tf, suggestions_box, sev_dd, notes_tf, date_tf],
        ),
        actions=[
            ft.TextButton(content="Αποθήκευση", on_click=save_a),
            ft.TextButton(content="Ακύρωση", on_click=lambda ev: app.close_dialog()),
        ],
    )
    app.page.show_dialog(dlg)


def _pdf_mc(pdf, h: float, text: str):
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, h, text, new_x="LMARGIN", new_y="NEXT")


def export_patient_card_pdf(app, patient: dict, pdf_cls, open_fn):
    """Generate a clean PDF summary of the Patient Dashboard Card."""
    pid = patient["id"]
    allergies = database.get_allergies(patient_id=pid)
    conditions = database.get_conditions(patient_id=pid)
    meds = [calculations._parse_med_record(m) for m in database.get_all_medications(patient_id=pid)]
    safety = pharma_kb.get_patient_safety_summary(pid)

    pdf = pdf_cls()
    pdf.alias_nb_pages()
    pdf.add_page()
    ff = pdf.font_family_name

    # Header
    pdf.set_font(ff, "B", 16)
    _pdf_mc(pdf, 10, f"Καρτέλα Ασθενή: {patient['name']}")
    pdf.set_font(ff, size=10)
    age_s = _calc_age_str(patient["birth_date"]) or "-"
    _pdf_mc(pdf, 6, f"Ηλικία / Γέννηση: {age_s}   |   Ημ/νία Εκτύπωσης: {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    if patient["notes"]:
        _pdf_mc(pdf, 6, f"Σημειώσεις: {patient['notes']}")
    pdf.ln(3)

    # Allergies
    pdf.set_font(ff, "B", 12)
    pdf.set_text_color(185, 28, 28)
    _pdf_mc(pdf, 8, "Γνωστές Αλλεργίες")
    pdf.set_text_color(0, 0, 0)
    pdf.set_font(ff, size=10)
    if not allergies:
        _pdf_mc(pdf, 6, "• Καμία δηλωμένη αλλεργία")
    else:
        for al in allergies:
            extra = f" — {al['reaction_notes']}" if al["reaction_notes"] else ""
            t_lbl = ALLERGY_TYPE_LABELS.get(al["target_type"], al["target_type"])
            _pdf_mc(pdf, 6, f"• [{al['severity']}] {al['target_name']} ({t_lbl}){extra}")
    pdf.ln(2)

    # Conditions
    pdf.set_font(ff, "B", 12)
    _pdf_mc(pdf, 8, "Παθήσεις")
    pdf.set_font(ff, size=10)
    if not conditions:
        _pdf_mc(pdf, 6, "• Δεν έχουν καταχωρηθεί παθήσεις")
    else:
        for cd in conditions:
            if cd["is_chronic"]:
                lbl = "Χρόνια"
            else:
                lbl = f"Πεπερασμένη ({cd['start_date']} έως {cd['end_date']}, {cd['status']})"
            _pdf_mc(pdf, 6, f"• {cd['name']} — {lbl}")
    pdf.ln(2)

    # Medications
    pdf.set_font(ff, "B", 12)
    _pdf_mc(pdf, 8, "Ενεργή Φαρμακευτική Αγωγή")
    pdf.set_font(ff, size=10)
    if not meds:
        _pdf_mc(pdf, 6, "• Κανένα φάρμακο")
    else:
        for m in meds:
            ings = database.get_medication_ingredients(m["id"])
            ing_txt = ", ".join(f"{i['name_en']} {i['strength']}{i['unit']}".strip() for i in ings)
            ing_part = f" [{ing_txt}]" if ing_txt else ""
            cond_part = f" (Πάθηση: {m['condition_name']})" if m["condition_name"] else ""
            times = ", ".join(m["schedule_times"])
            freq = calculations.format_frequency_label(m["frequency_type"], m["frequency_value"])
            _pdf_mc(
                pdf,
                6,
                f"• {m['name']}{ing_part} — {calculations.format_qty(m['dose_amount'])} × {times} ({freq}, {m['meal_relation']}){cond_part}",
            )
    pdf.ln(2)

    # Safety Alerts
    pdf.set_font(ff, "B", 12)
    _pdf_mc(pdf, 8, "Έλεγχος Ασφάλειας (Αλλεργίες & Αλληλεπιδράσεις)")
    pdf.set_font(ff, size=9)
    if safety["status"] == "safe":
        _pdf_mc(pdf, 6, "• Κανένας εντοπισμένος κίνδυνος αλληλεπίδρασης ή αλλεργίας.")
    else:
        for c in safety["allergy_conflicts"]:
            _pdf_mc(pdf, 5, f"• [ΑΛΛΕΡΓΙΑ - {c['severity']}] {c['med_name']}: {c['reason']}")
        for d in safety["duplicates"]:
            _pdf_mc(pdf, 5, f"• [ΔΙΠΛΗ ΔΡΑΣΤΙΚΗ] {d['ingredient']}: {', '.join(d['meds'])}")
        for ix in safety["interactions"]:
            _pdf_mc(pdf, 5, f"• [{ix['severity'].upper()}] {ix['med_a']} + {ix['med_b']}: {ix['description']} ({ix['recommendation']})")
        for fx in safety.get("food_interactions", []):
            _pdf_mc(pdf, 5, f"• [ΤΡΟΦΗ - {fx['severity'].upper()}] {fx['med_name']} + {fx['food']}: {fx['description']} ({fx['recommendation']})")

    pdf.ln(4)
    pdf.set_font(ff, size=8)
    pdf.set_text_color(100, 100, 100)
    _pdf_mc(
        pdf,
        4,
        "Ιατρική Αποποίηση: Οι έλεγχοι αλληλεπιδράσεων και αλλεργιών έχουν αποκλειστικά ενημερωτικό χαρακτήρα και δεν υποκαθιστούν τη γνωμάτευση γιατρού ή φαρμακοποιού.",
    )

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    tmp.close()
    pdf.output(tmp.name)
    if app.is_android():
        with open(tmp.name, "rb") as f:
            pdf_bytes = f.read()

        async def _save():
            await app.file_picker.save_file(
                dialog_title="Αποθήκευση Καρτέλας Ασθενή",
                file_name=f"kartela_{patient['name'].replace(' ', '_')}.pdf",
                allowed_extensions=["pdf"],
                src_bytes=pdf_bytes,
            )

        app.page.run_task(_save)
    else:
        open_fn(tmp.name)


def build_patient_dashboard(app, colors: dict, pdf_cls, open_fn) -> ft.Container:
    """Build the full Patient Dashboard Card tab."""
    SURFACE = colors["SURFACE"]
    SURFACE_ALT = colors["SURFACE_ALT"]
    BORDER_COLOR = colors["BORDER_COLOR"]
    PRIMARY = colors["PRIMARY"]
    PRIMARY_DARK = colors["PRIMARY_DARK"]
    PRIMARY_LIGHT = colors["PRIMARY_LIGHT"]
    PRIMARY_BG = colors["PRIMARY_BG"]
    TEXT_PRIMARY = colors["TEXT_PRIMARY"]
    TEXT_SECONDARY = colors["TEXT_SECONDARY"]
    TEXT_MUTED = colors["TEXT_MUTED"]
    AMBER = colors["AMBER"]
    AMBER_BG = colors["AMBER_BG"]
    RED = colors["RED"]
    RED_BG = colors["RED_BG"]

    patients = database.get_all_patients()
    target_pid = app.active_patient_id
    if (target_pid is None or target_pid == 0) and patients:
        target_pid = patients[0]["id"]
    patient = database.get_patient(target_pid) if target_pid else (patients[0] if patients else None)
    if not patient:
        return ft.Container(padding=20, content=ft.Text("Δεν βρέθηκε ασθενής."))

    pid = patient["id"]
    allergies = database.get_allergies(patient_id=pid)
    conditions = database.get_conditions(patient_id=pid)
    meds = [calculations._parse_med_record(m) for m in database.get_all_medications(patient_id=pid)]
    safety = pharma_kb.get_patient_safety_summary(pid)

    # Patient selector bar (when multiple patients exist)
    p_dd = ft.Dropdown(
        label="Επιλογή Καρτέλας Ασθενή",
        value=str(pid),
        width=260,
        border=ft.OutlineInputBorder(border_radius=8),
        options=[ft.dropdown.Option(str(p["id"]), p["name"]) for p in patients],
    )
    p_dd.on_change = lambda ev: app.set_active_patient(int(p_dd.value), refresh_ui=True)

    # 1. Identity Card
    age_txt = _calc_age_str(patient["birth_date"])
    identity_card = ft.Container(
        bgcolor=SURFACE,
        border=ft.Border.all(1, BORDER_COLOR),
        border_radius=12,
        padding=16,
        content=ft.Column(
            spacing=8,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    wrap=True,
                    run_spacing=8,
                    controls=[
                        ft.Row(
                            spacing=12,
                            controls=[
                                ft.Container(
                                    width=44,
                                    height=44,
                                    border_radius=22,
                                    bgcolor=patient["color_hex"],
                                    alignment=ft.Alignment(0, 0),
                                    content=ft.Icon(ft.Icons.PERSON_ROUNDED, color="#ffffff", size=24),
                                ),
                                ft.Column(
                                    spacing=2,
                                    controls=[
                                        ft.Text(patient["name"], size=18, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                        ft.Text(
                                            age_txt or "Δεν έχει οριστεί ημ/νία γέννησης",
                                            size=12,
                                            color=TEXT_SECONDARY,
                                        ),
                                    ],
                                ),
                            ],
                        ),
                        ft.Row(
                            spacing=8,
                            wrap=True,
                            controls=[
                                p_dd,
                                ft.Button(
                                    content="Διαχείριση Ασθενών",
                                    icon=ft.Icons.MANAGE_ACCOUNTS_ROUNDED,
                                    bgcolor=SURFACE_ALT,
                                    color=TEXT_PRIMARY,
                                    on_click=lambda ev: open_patients_manager_dialog(app, colors),
                                ),
                                ft.Button(
                                    content="Εξαγωγή Καρτέλας (PDF)",
                                    icon=ft.Icons.PICTURE_AS_PDF_ROUNDED,
                                    bgcolor=PRIMARY_DARK,
                                    color="#ffffff",
                                    on_click=lambda ev: export_patient_card_pdf(app, patient, pdf_cls, open_fn),
                                ),
                            ],
                        ),
                    ],
                ),
                ft.Text(
                    f"Σημειώσεις: {patient['notes']}" if patient["notes"] else "Σημειώσεις: Καμία καταχωρημένη σημείωση.",
                    size=12,
                    color=TEXT_SECONDARY,
                ),
            ],
        ),
    )

    # 2. Safety Badge & Alerts Card
    food_ix = safety.get("food_interactions", [])
    if safety["status"] == "danger":
        s_color, s_bg, s_icon = RED, RED_BG, ft.Icons.GPP_BAD_ROUNDED
        s_title = f"ΠΡΟΣΟΧΗ: {len(safety['allergy_conflicts'])} συγκρούσεις αλλεργίας • {len(safety['interactions'])} αλληλεπιδράσεις • {len(food_ix)} απαγορεύσεις τροφών"
    elif safety["status"] == "warning":
        s_color, s_bg, s_icon = AMBER, AMBER_BG, ft.Icons.WARNING_AMBER_ROUNDED
        s_title = f"Προσοχή: {len(safety['interactions'])} αλληλεπιδράσεις • {len(food_ix)} περιορισμοί τροφών • {len(safety['duplicates'])} διπλές δραστικές"
    else:
        s_color, s_bg, s_icon = PRIMARY_LIGHT, PRIMARY_BG, ft.Icons.VERIFIED_USER_ROUNDED
        s_title = "Κανένας εντοπισμένος κίνδυνος αλληλεπίδρασης, τροφής ή αλλεργίας"

    safety_details = []
    for c in safety["allergy_conflicts"]:
        safety_details.append(
            ft.Text(f"• [ΑΛΛΕΡΓΙΑ {c['severity']}] {c['med_name']}: {c['reason']}", size=12, weight=ft.FontWeight.BOLD, color=RED)
        )
    for d in safety["duplicates"]:
        safety_details.append(
            ft.Text(f"• [ΔΙΠΛΗ ΔΡΑΣΤΙΚΗ] {d['ingredient']} περιέχεται σε: {', '.join(d['meds'])}", size=12, weight=ft.FontWeight.BOLD, color=AMBER)
        )
    for ix in safety["interactions"]:
        ix_col = RED if ix["severity"] == "major" else (AMBER if ix["severity"] == "moderate" else PRIMARY_LIGHT)
        safety_details.append(
            ft.Container(
                bgcolor=SURFACE,
                border=ft.Border.all(1, ix_col),
                border_radius=8,
                padding=8,
                content=ft.Column(
                    spacing=2,
                    controls=[
                        ft.Text(
                            f"[{ix['severity'].upper()}] {ix['med_a']} ({ix['substance_a']}) + {ix['med_b']} ({ix['substance_b']})",
                            size=12,
                            weight=ft.FontWeight.BOLD,
                            color=ix_col,
                        ),
                        ft.Text(ix["description"], size=11, color=TEXT_PRIMARY),
                        ft.Text(f"Σύσταση: {ix['recommendation']}", size=11, italic=True, color=TEXT_SECONDARY),
                    ],
                ),
            )
        )
    for fx in food_ix:
        fx_col = RED if fx["severity"] == "major" else AMBER
        safety_details.append(
            ft.Container(
                bgcolor=SURFACE,
                border=ft.Border.all(1, fx_col),
                border_radius=8,
                padding=8,
                content=ft.Column(
                    spacing=2,
                    controls=[
                        ft.Text(
                            f"🍽️ [ΤΡΟΦΗ / ΠΟΤΟ] {fx['med_name']} ({fx['substance']}) ✕ {fx['food']}",
                            size=12,
                            weight=ft.FontWeight.BOLD,
                            color=fx_col,
                        ),
                        ft.Text(fx["description"], size=11, color=TEXT_PRIMARY),
                        ft.Text(f"Σύσταση: {fx['recommendation']}", size=11, italic=True, color=TEXT_SECONDARY),
                    ],
                ),
            )
        )

    async def open_openfda_dialog(ev):
        if not meds:
            app.show_warning("Δεν υπάρχουν καταχωρημένα φάρμακα.")
            return
        med_choices = [ft.dropdown.Option(m["name"], m["name"]) for m in meds]
        med_dd = ft.Dropdown(
            label="Επιλέξτε φάρμακο",
            value=meds[0]["name"],
            width=320,
            border=ft.OutlineInputBorder(border_radius=8),
            options=med_choices,
        )
        result_col = ft.Column(
            spacing=8,
            scroll=ft.ScrollMode.AUTO,
            controls=[ft.Text("Πατήστε «Αναζήτηση openFDA» για να αντληθούν επίσημες πληροφορίες.", size=12, color=TEXT_SECONDARY)],
        )
        fetch_btn = ft.Button(
            content="Αναζήτηση openFDA",
            icon=ft.Icons.CLOUD_DOWNLOAD_ROUNDED,
            bgcolor=PRIMARY_DARK,
            color="#ffffff",
        )

        async def do_fetch(e2):
            target = med_dd.value or meds[0]["name"]
            # Prefer canonical active ingredient if available
            sel_med = next((m for m in meds if m["name"] == target), None)
            query = target
            if sel_med:
                ings = database.get_medication_ingredients(sel_med["id"])
                if ings:
                    query = ings[0]["name_en"]
                else:
                    loc = pharma_kb.lookup_drug_local(target)
                    if loc and loc["ingredients"]:
                        query = loc["ingredients"][0]["name_en"]

            fetch_btn.disabled = True
            result_col.controls = [ft.ProgressRing(width=24, height=24)]
            app.page.update()
            try:
                import asyncio
                res = await asyncio.to_thread(pharma_kb.fetch_openfda_interactions, query)
                result_col.controls.clear()
                if not res:
                    result_col.controls.append(ft.Text(f"Δεν βρέθηκε λήμμα openFDA για «{query}».", size=12, color=AMBER))
                else:
                    result_col.controls.append(
                        ft.Text(f"{res['brand_name']} ({res['generic_name']})", size=13, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)
                    )
                    if res["contraindications"]:
                        result_col.controls.append(ft.Text("Αντενδείξεις (Contraindications):", size=12, weight=ft.FontWeight.BOLD, color=RED))
                        result_col.controls.append(ft.Text(res["contraindications"][:1800], size=11, color=TEXT_PRIMARY, selectable=True))
                    if res["drug_interactions"]:
                        result_col.controls.append(ft.Text("Αλληλεπιδράσεις (Drug Interactions):", size=12, weight=ft.FontWeight.BOLD, color=AMBER))
                        result_col.controls.append(ft.Text(res["drug_interactions"][:2500], size=11, color=TEXT_PRIMARY, selectable=True))
                    if not res["contraindications"] and not res["drug_interactions"]:
                        result_col.controls.append(ft.Text("Δεν αναφέρονται ειδικές αλληλεπιδράσεις στο φύλλο οδηγιών.", size=12, color=TEXT_SECONDARY))
            except Exception as ex:
                result_col.controls = [ft.Text(f"Σφάλμα σύνδεσης με openFDA: {ex}", size=12, color=RED)]
            finally:
                fetch_btn.disabled = False
                app.page.update()

        fetch_btn.on_click = do_fetch
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Επίσημες Πληροφορίες openFDA", weight=ft.FontWeight.BOLD),
            bgcolor=SURFACE,
            content=ft.Container(
                width=480,
                height=380,
                content=ft.Column(
                    spacing=10,
                    controls=[
                        ft.Row(spacing=8, wrap=True, controls=[med_dd, fetch_btn]),
                        ft.Divider(color=BORDER_COLOR),
                        ft.Container(expand=True, content=result_col),
                    ],
                ),
            ),
            actions=[ft.TextButton(content="Κλείσιμο", on_click=lambda e2: app.close_dialog())],
        )
        app.page.show_dialog(dlg)

    async def open_drugs_com(ev):
        substances: list[str] = []
        seen = set()
        for m in meds:
            ings = database.get_medication_ingredients(m["id"])
            if not ings:
                loc = pharma_kb.lookup_drug_local(m["name"])
                if loc:
                    ings = loc["ingredients"]
            for i in ings:
                nm = (i.get("name_en") or "").strip()
                if nm and nm.lower() not in seen:
                    seen.add(nm.lower())
                    substances.append(nm)
        if substances:
            await app.clipboard.set(", ".join(substances))
            app.show_success(f"Αντιγράφηκαν {len(substances)} δραστικές ουσίες — επικολλήστε τες στο Drugs.com.")
        await app.url_launcher.launch_url("https://www.drugs.com/drug_interactions.html")

    safety_card = ft.Container(
        bgcolor=s_bg,
        border=ft.Border.all(1, s_color),
        border_radius=12,
        padding=14,
        content=ft.Column(
            spacing=8,
            controls=[
                ft.Row(
                    spacing=10,
                    controls=[
                        ft.Icon(s_icon, color=s_color, size=24),
                        ft.Text(s_title, size=13, weight=ft.FontWeight.BOLD, color=s_color, expand=True),
                    ],
                ),
                *safety_details,
                ft.Row(
                    spacing=8,
                    wrap=True,
                    controls=[
                        ft.Button(
                            content="Άντληση από openFDA",
                            icon=ft.Icons.CLOUD_DOWNLOAD_ROUNDED,
                            bgcolor=SURFACE,
                            color=PRIMARY_LIGHT,
                            on_click=open_openfda_dialog,
                        ),
                        ft.Button(
                            content="Έλεγχος στο Drugs.com",
                            icon=ft.Icons.OPEN_IN_NEW_ROUNDED,
                            bgcolor=SURFACE,
                            color=TEXT_PRIMARY,
                            on_click=open_drugs_com,
                        ),
                    ],
                ),
                ft.Text(
                    "Ιατρική Αποποίηση: Οι έλεγχοι έχουν ενημερωτικό χαρακτήρα και δεν υποκαθιστούν τη γνωμάτευση γιατρού ή φαρμακοποιού.",
                    size=10,
                    italic=True,
                    color=TEXT_MUTED,
                ),
            ],
        ),
    )

    # 3. Allergies Card (Red Warning Frame)
    allergy_rows = []
    for al in allergies:
        sev_col = RED if al["severity"] == "Σοβαρή" else (AMBER if al["severity"] == "Μέτρια" else TEXT_SECONDARY)
        allergy_rows.append(
            ft.Container(
                bgcolor=SURFACE,
                border=ft.Border.all(1, sev_col),
                border_radius=8,
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Column(
                            spacing=1,
                            expand=True,
                            controls=[
                                ft.Text(f"{al['target_name']}  [{al['severity']}]", size=12, weight=ft.FontWeight.BOLD, color=sev_col),
                                ft.Text(
                                    f"Τύπος: {ALLERGY_TYPE_LABELS.get(al['target_type'], al['target_type'])}" + (f" • {al['reaction_notes']}" if al["reaction_notes"] else ""),
                                    size=11,
                                    color=TEXT_SECONDARY,
                                ),
                            ],
                        ),
                        ft.IconButton(
                            icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                            icon_color=RED,
                            icon_size=18,
                            tooltip="Διαγραφή αλλεργίας",
                            on_click=lambda ev, aid=al["id"]: (
                                database.delete_allergy(aid),
                                app._render_current_tab(),
                                app.show_success("Η αλλεργία διαγράφηκε."),
                            ),
                        ),
                    ],
                ),
            )
        )

    allergies_card = ft.Container(
        bgcolor=RED_BG if allergies else SURFACE,
        border=ft.Border.all(1, RED if allergies else BORDER_COLOR),
        border_radius=12,
        padding=14,
        content=ft.Column(
            spacing=8,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Row(
                            spacing=8,
                            controls=[
                                ft.Icon(ft.Icons.WARNING_ROUNDED, color=RED, size=20),
                                ft.Text("Γνωστές Αλλεργίες", size=14, weight=ft.FontWeight.BOLD, color=RED if allergies else TEXT_PRIMARY),
                            ],
                        ),
                        ft.Button(
                            content="+ Αλλεργία",
                            bgcolor=RED,
                            color="#ffffff",
                            on_click=lambda ev: open_allergy_dialog(app, pid, colors),
                        ),
                    ],
                ),
                *(allergy_rows if allergy_rows else [ft.Text("Δεν έχουν δηλωθεί αλλεργίες.", size=12, color=TEXT_SECONDARY)]),
            ],
        ),
    )

    # 4. Conditions Card (Active + Finite Progress Bar + History)
    cond_rows = []
    today_d = date.today()
    for cd in conditions:
        is_done = cd["status"] == "Ολοκληρωμένη"
        badge_col = TEXT_MUTED if is_done else (PRIMARY_LIGHT if cd["is_chronic"] else AMBER)
        progress_ctrl = None
        if cd["is_chronic"]:
            sub_lbl = "Χρόνια πάθηση"
        else:
            sub_lbl = f"{cd['start_date']} → {cd['end_date']} ({cd['status']})"
            try:
                sd = datetime.strptime(cd["start_date"], "%Y-%m-%d").date()
                ed = datetime.strptime(cd["end_date"], "%Y-%m-%d").date()
                tot = max(1, (ed - sd).days + 1)
                elap = max(0, min(tot, (today_d - sd).days + 1)) if today_d >= sd else 0
                sub_lbl = f"Ημέρα {elap} από {tot} ({cd['start_date']} → {cd['end_date']})"
                progress_ctrl = ft.ProgressBar(value=elap / tot, color=PRIMARY_LIGHT if not is_done else TEXT_MUTED, bgcolor=SURFACE_ALT, height=6)
            except Exception:
                pass

        col_ctrls = [
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Text(cd["name"], size=13, weight=ft.FontWeight.BOLD, color=TEXT_MUTED if is_done else TEXT_PRIMARY),
                    ft.Container(
                        bgcolor=SURFACE_ALT,
                        border=ft.Border.all(1, badge_col),
                        border_radius=6,
                        padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                        content=ft.Text("Ιστορικό" if is_done else ("Χρόνια" if cd["is_chronic"] else "Πεπερασμένη"), size=10, weight=ft.FontWeight.BOLD, color=badge_col),
                    ),
                ],
            ),
            ft.Text(sub_lbl, size=11, color=TEXT_SECONDARY),
        ]
        if progress_ctrl is not None:
            col_ctrls.append(progress_ctrl)

        cond_rows.append(
            ft.Container(
                bgcolor=SURFACE_ALT,
                border=ft.Border.all(1, BORDER_COLOR),
                border_radius=8,
                padding=10,
                on_click=lambda ev, c_obj=cd: open_condition_dialog(app, pid, colors, c_obj),
                content=ft.Column(spacing=4, controls=col_ctrls),
            )
        )

    conditions_card = ft.Container(
        bgcolor=SURFACE,
        border=ft.Border.all(1, BORDER_COLOR),
        border_radius=12,
        padding=14,
        content=ft.Column(
            spacing=8,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Row(
                            spacing=8,
                            controls=[
                                ft.Icon(ft.Icons.MEDICAL_INFORMATION_ROUNDED, color=PRIMARY_LIGHT, size=20),
                                ft.Text("Παθήσεις & Ιστορικό", size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ],
                        ),
                        ft.Button(
                            content="+ Πάθηση",
                            bgcolor=PRIMARY_DARK,
                            color="#ffffff",
                            on_click=lambda ev: open_condition_dialog(app, pid, colors, None),
                        ),
                    ],
                ),
                *(cond_rows if cond_rows else [ft.Text("Δεν έχουν καταχωρηθεί παθήσεις.", size=12, color=TEXT_SECONDARY)]),
            ],
        ),
    )

    # 5. Active Medications grouped with sufficiency & ingredients
    med_rows = []
    for m in meds:
        ings = database.get_medication_ingredients(m["id"])
        ing_str = ", ".join(f"{i['name_en']} {i['strength']}{i['unit']}".strip() for i in ings)
        suff = calculations.compute_condition_sufficiency(m)
        suff_txt = ""
        suff_col = PRIMARY_LIGHT
        if suff and not suff["completed"]:
            if suff["sufficient"]:
                suff_txt = f"Επαρκεί για όλη τη διάρκεια (απαιτούνται {calculations.format_qty(suff['required_remaining'])})"
            else:
                suff_txt = f"Απαιτούνται {calculations.format_qty(suff['required_remaining'])}, έχετε {calculations.format_qty(suff['current_stock'])} — λείπουν {calculations.format_qty(suff['deficit'])}"
                suff_col = RED

        med_rows.append(
            ft.Container(
                bgcolor=SURFACE_ALT,
                border=ft.Border.all(1, BORDER_COLOR),
                border_radius=8,
                padding=10,
                on_click=lambda ev, minfo=m: app.open_medication_dialog(med_info=minfo),
                content=ft.Column(
                    spacing=3,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Row(
                                    spacing=6,
                                    controls=[
                                        ft.Text(m["name"], size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY if m.get("is_active", True) else TEXT_MUTED),
                                        *(
                                            [
                                                ft.Container(
                                                    bgcolor=SURFACE,
                                                    border=ft.Border.all(1, TEXT_MUTED),
                                                    border_radius=5,
                                                    padding=ft.Padding.symmetric(horizontal=5, vertical=1),
                                                    content=ft.Text("Ανενεργό", size=9, weight=ft.FontWeight.BOLD, color=TEXT_MUTED),
                                                )
                                            ]
                                            if not m.get("is_active", True)
                                            else []
                                        ),
                                    ],
                                ),
                                ft.Text(m["condition_name"] or "Γενική αγωγή", size=11, color=PRIMARY_LIGHT),
                            ],
                        ),
                        ft.Text(
                            f"{calculations.format_qty(m['dose_amount'])} / φορά • {', '.join(m['schedule_times'])} • {calculations.format_frequency_label(m['frequency_type'], m['frequency_value'])}",
                            size=11,
                            color=TEXT_SECONDARY,
                        ),
                        *(
                            [ft.Text(f"Δραστικές: {ing_str}", size=11, color=TEXT_MUTED)]
                            if ing_str
                            else []
                        ),
                        *(
                            [ft.Text(suff_txt, size=11, weight=ft.FontWeight.BOLD, color=suff_col)]
                            if suff_txt
                            else []
                        ),
                    ],
                ),
            )
        )

    meds_card = ft.Container(
        bgcolor=SURFACE,
        border=ft.Border.all(1, BORDER_COLOR),
        border_radius=12,
        padding=14,
        content=ft.Column(
            spacing=8,
            controls=[
                ft.Row(
                    spacing=8,
                    controls=[
                        ft.Icon(ft.Icons.MEDICATION_ROUNDED, color=PRIMARY_LIGHT, size=20),
                        ft.Text(f"Φαρμακευτική Αγωγή ({len(meds)})", size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ],
                ),
                *(med_rows if med_rows else [ft.Text("Δεν υπάρχουν καταχωρημένα φάρμακα για αυτόν τον ασθενή.", size=12, color=TEXT_SECONDARY)]),
            ],
        ),
    )

    is_desk = app.is_desktop()
    return ft.Container(
        padding=18 if is_desk else 12,
        expand=True,
        content=ft.Column(
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                identity_card,
                safety_card,
                ft.ResponsiveRow(
                    spacing=12,
                    run_spacing=12,
                    controls=[
                        ft.Container(col={"xs": 12, "md": 6}, content=allergies_card),
                        ft.Container(col={"xs": 12, "md": 6}, content=conditions_card),
                    ],
                ),
                meds_card,
            ],
        ),
    )
