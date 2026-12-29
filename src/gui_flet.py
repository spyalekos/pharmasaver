import asyncio
import json
import os
import platform
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta

import flet as ft
from fpdf import FPDF

import calculations
import database
import patient_dashboard
import pharma_kb
import sync_service
from version import __version__

# Modern Emerald Green Theme (Dark & Light palettes)
BG_DARK = "#080f0c"
SURFACE = "#0f1c17"
SURFACE_ALT = "#162922"
SURFACE_HOVER = "#1d352c"
BORDER_COLOR = "#214034"
PRIMARY = "#10b981"
PRIMARY_DARK = "#059669"
PRIMARY_LIGHT = "#34d399"
PRIMARY_BG = "#0d2e22"
TEXT_PRIMARY = "#f8fafc"
TEXT_SECONDARY = "#94a3b8"
TEXT_MUTED = "#64748b"
AMBER = "#f59e0b"
AMBER_BG = "#2e220a"
RED = "#ef4444"
RED_BG = "#2e1014"


def apply_palette(dark: bool):
    global BG_DARK, SURFACE, SURFACE_ALT, SURFACE_HOVER, BORDER_COLOR
    global PRIMARY, PRIMARY_DARK, PRIMARY_LIGHT, PRIMARY_BG
    global TEXT_PRIMARY, TEXT_SECONDARY, TEXT_MUTED
    global AMBER, AMBER_BG, RED, RED_BG
    if dark:
        BG_DARK = "#080f0c"
        SURFACE = "#0f1c17"
        SURFACE_ALT = "#162922"
        SURFACE_HOVER = "#1d352c"
        BORDER_COLOR = "#214034"
        PRIMARY = "#10b981"
        PRIMARY_DARK = "#059669"
        PRIMARY_LIGHT = "#34d399"
        PRIMARY_BG = "#0d2e22"
        TEXT_PRIMARY = "#f8fafc"
        TEXT_SECONDARY = "#94a3b8"
        TEXT_MUTED = "#64748b"
        AMBER = "#f59e0b"
        AMBER_BG = "#2e220a"
        RED = "#ef4444"
        RED_BG = "#2e1014"
    else:
        BG_DARK = "#f1f7f4"
        SURFACE = "#ffffff"
        SURFACE_ALT = "#e6f2ec"
        SURFACE_HOVER = "#d7ebe1"
        BORDER_COLOR = "#c2dfd0"
        PRIMARY = "#059669"
        PRIMARY_DARK = "#047857"
        PRIMARY_LIGHT = "#059669"
        PRIMARY_BG = "#d1fae5"
        TEXT_PRIMARY = "#0f172a"
        TEXT_SECONDARY = "#475569"
        TEXT_MUTED = "#64748b"
        AMBER = "#b45309"
        AMBER_BG = "#fef3c7"
        RED = "#dc2626"
        RED_BG = "#fee2e2"

GREEK_MONTHS = [
    "",
    "Ιανουάριος",
    "Φεβρουάριος",
    "Μάρτιος",
    "Απρίλιος",
    "Μάιος",
    "Ιούνιος",
    "Ιούλιος",
    "Αύγουστος",
    "Σεπτέμβριος",
    "Οκτώβριος",
    "Νοέμβριος",
    "Δεκέμβριος",
]

MEAL_RELATIONS = [
    "Οποτεδήποτε",
    "Πριν το φαγητό",
    "Μετά το φαγητό",
    "Με άδειο στομάχι",
]


def _find_unicode_fonts() -> tuple[str | None, str | None]:
    """Find Greek-capable regular and bold TTF fonts across Android, Windows, and Linux."""
    candidates = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidates.append((
            os.path.join(sys._MEIPASS, "assets", "fonts", "DejaVuSans.ttf"),
            os.path.join(sys._MEIPASS, "assets", "fonts", "DejaVuSans-Bold.ttf"),
        ))
    here = os.path.dirname(os.path.abspath(__file__))
    candidates.append((
        os.path.join(here, "assets", "fonts", "DejaVuSans.ttf"),
        os.path.join(here, "assets", "fonts", "DejaVuSans-Bold.ttf"),
    ))
    candidates.extend([
        ("/system/fonts/NotoSans-Regular.ttf", "/system/fonts/NotoSans-Bold.ttf"),
        ("/system/fonts/Roboto-Regular.ttf", "/system/fonts/Roboto-Bold.ttf"),
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/truetype/freefont/FreeSans.ttf", "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf"),
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    ])
    for reg, bold in candidates:
        if os.path.exists(reg):
            return reg, (bold if os.path.exists(bold) else reg)
    return None, None


def _open_file_cross_platform(path: str):
    if sys.platform == "win32":
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def _parse_float(raw: str, default: float = 0.0) -> float:
    text = (raw or "").strip().replace(",", ".")
    if not text:
        return default
    return float(text)


class PDF(FPDF):
    """Custom PDF class with cross-platform Unicode font and page numbers."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.reg_font, self.bold_font = _find_unicode_fonts()
        self.font_family_name = "Helvetica"
        if self.reg_font:
            self.add_font("AppFont", "", self.reg_font)
            self.add_font("AppFont", "B", self.bold_font or self.reg_font)
            self.font_family_name = "AppFont"

    def footer(self):
        self.set_y(-15)
        self.set_font(self.font_family_name, size=8)
        self.cell(0, 10, f"Σελίδα {self.page_no()}/{{nb}}", align="R")


class MedicationApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.page.title = f"Pharmopheleia - Διαχειριστής Φαρμάκων v{__version__}"
        if self.is_desktop():
            self.page.window.width = 1280
            self.page.window.height = 780
        database.create_tables()
        saved_theme = database.get_setting("theme_mode", "dark")
        self.is_dark_mode = saved_theme != "light"
        apply_palette(self.is_dark_mode)

        self.page.theme_mode = ft.ThemeMode.DARK if self.is_dark_mode else ft.ThemeMode.LIGHT
        self.page.bgcolor = BG_DARK
        self.page.theme = ft.Theme(
            color_scheme_seed=PRIMARY,
            navigation_bar_theme=ft.NavigationBarTheme(
                height=64,
                label_text_style=ft.TextStyle(size=10, weight=ft.FontWeight.W_500),
            ),
        )
        self.page.padding = 0

        self.file_picker = ft.FilePicker()
        self.url_launcher = ft.UrlLauncher()
        self.clipboard = ft.Clipboard()
        self.page.services.append(self.file_picker)
        self.page.services.append(self.url_launcher)
        self.page.services.append(self.clipboard)

        self.selected_med_id: int | None = None
        self.search_query: str = ""
        self.current_nav_index: int = 0
        self.condition_filter_id: int | None = None

        saved_pid = database.get_setting("active_patient_id", "all")
        if saved_pid == "0":
            self.active_patient_id = 0
        elif saved_pid and saved_pid != "all":
            try:
                pid_int = int(saved_pid)
                self.active_patient_id = pid_int if database.get_patient(pid_int) else None
            except ValueError:
                self.active_patient_id = None
        else:
            self.active_patient_id = None

        today = datetime.now().date()
        self.cal_year: int = today.year
        self.cal_month: int = today.month
        self.cal_selected_date: date = today

        self.med_table: ft.DataTable | None = None
        self.stock_table: ft.DataTable | None = None
        self.summary_row: ft.Row | None = None
        self.schedule_col: ft.Column | None = None
        self.cal_grid_col: ft.Column | None = None
        self.cal_detail_col: ft.Column | None = None
        self.cal_month_label: ft.Text | None = None
        self.patient_switcher_btn: ft.Container | None = None

        self.build()

    def _palette_dict(self) -> dict:
        return {
            "BG_DARK": BG_DARK,
            "SURFACE": SURFACE,
            "SURFACE_ALT": SURFACE_ALT,
            "SURFACE_HOVER": SURFACE_HOVER,
            "BORDER_COLOR": BORDER_COLOR,
            "PRIMARY": PRIMARY,
            "PRIMARY_DARK": PRIMARY_DARK,
            "PRIMARY_LIGHT": PRIMARY_LIGHT,
            "PRIMARY_BG": PRIMARY_BG,
            "TEXT_PRIMARY": TEXT_PRIMARY,
            "TEXT_SECONDARY": TEXT_SECONDARY,
            "TEXT_MUTED": TEXT_MUTED,
            "AMBER": AMBER,
            "AMBER_BG": AMBER_BG,
            "RED": RED,
            "RED_BG": RED_BG,
        }

    def set_active_patient(self, pid: int | None, refresh_ui: bool = True):
        self.active_patient_id = pid
        self.condition_filter_id = None
        database.set_setting("active_patient_id", str(pid) if pid is not None else "all")
        self.refresh_patient_switcher()
        if refresh_ui:
            self._render_current_tab()

    def _patient_switcher_content(self) -> ft.Row:
        if self.active_patient_id is None:
            return ft.Row(
                spacing=6,
                tight=True,
                controls=[
                    ft.Icon(ft.Icons.GROUPS_ROUNDED, size=16, color=PRIMARY_LIGHT),
                    ft.Text("Όλοι" if not self.is_desktop() else "Όλοι οι Ασθενείς", size=12, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=16, color=TEXT_SECONDARY),
                ],
            )
        if self.active_patient_id == 0:
            return ft.Row(
                spacing=6,
                tight=True,
                controls=[
                    ft.Icon(ft.Icons.INVENTORY_2_ROUNDED, size=16, color=TEXT_SECONDARY),
                    ft.Text("Απόθεμα" if not self.is_desktop() else "Κοινό Απόθεμα", size=12, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=16, color=TEXT_SECONDARY),
                ],
            )
        p = database.get_patient(self.active_patient_id)
        if not p:
            self.active_patient_id = None
            return self._patient_switcher_content()
        return ft.Row(
            spacing=6,
            tight=True,
            controls=[
                ft.Container(width=10, height=10, border_radius=5, bgcolor=p["color_hex"]),
                ft.Text(p["name"], size=12, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=16, color=TEXT_SECONDARY),
            ],
        )

    def refresh_patient_switcher(self):
        if self.patient_switcher_btn is not None:
            self.patient_switcher_btn.content = self._patient_switcher_content()

    def _open_patient_switcher_menu(self, e):
        patients = database.get_all_patients()
        items = [
            ft.Container(
                bgcolor=PRIMARY_BG if self.active_patient_id is None else SURFACE_ALT,
                border=ft.Border.all(1, PRIMARY if self.active_patient_id is None else BORDER_COLOR),
                border_radius=8,
                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                on_click=lambda ev: (self.page.pop_dialog(), self.set_active_patient(None, refresh_ui=True)),
                content=ft.Row(
                    spacing=10,
                    controls=[
                        ft.Icon(ft.Icons.GROUPS_ROUNDED, size=18, color=PRIMARY_LIGHT),
                        ft.Text("Όλοι οι Ασθενείς", size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ],
                ),
            )
        ]
        for p in patients:
            is_sel = self.active_patient_id == p["id"]
            items.append(
                ft.Container(
                    bgcolor=PRIMARY_BG if is_sel else SURFACE_ALT,
                    border=ft.Border.all(1, PRIMARY if is_sel else BORDER_COLOR),
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                    on_click=lambda ev, pid=p["id"]: (self.page.pop_dialog(), self.set_active_patient(pid, refresh_ui=True)),
                    content=ft.Row(
                        spacing=10,
                        controls=[
                            ft.Container(width=12, height=12, border_radius=6, bgcolor=p["color_hex"]),
                            ft.Text(p["name"], size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        ],
                    ),
                )
            )

        items.append(
            ft.Container(
                bgcolor=PRIMARY_BG if self.active_patient_id == 0 else SURFACE_ALT,
                border=ft.Border.all(1, PRIMARY if self.active_patient_id == 0 else BORDER_COLOR),
                border_radius=8,
                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                on_click=lambda ev: (self.page.pop_dialog(), self.set_active_patient(0, refresh_ui=True)),
                content=ft.Row(
                    spacing=10,
                    controls=[
                        ft.Icon(ft.Icons.INVENTORY_2_ROUNDED, size=18, color=TEXT_SECONDARY),
                        ft.Text("Κοινό Απόθεμα (Δοσολογία = 0)", size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ],
                ),
            )
        )

        dlg = ft.AlertDialog(
            title=ft.Text("Επιλογή Ασθενή", weight=ft.FontWeight.BOLD),
            bgcolor=SURFACE,
            content=ft.Column(tight=True, spacing=8, width=320, controls=items),
            actions=[
                ft.Button(
                    content="Διαχείριση Ασθενών",
                    icon=ft.Icons.MANAGE_ACCOUNTS_ROUNDED,
                    bgcolor=PRIMARY_DARK,
                    color="#ffffff",
                    on_click=lambda ev: (
                        self.page.pop_dialog(),
                        patient_dashboard.open_patients_manager_dialog(self, self._palette_dict()),
                    ),
                ),
                ft.TextButton(content="Κλείσιμο", on_click=lambda ev: self.close_dialog()),
            ],
        )
        self.page.show_dialog(dlg)

    def build(self):
        is_desk = self.is_desktop()
        self.patient_switcher_btn = ft.Container(
            height=36,
            border_radius=18,
            bgcolor=SURFACE_ALT,
            border=ft.Border.all(1, PRIMARY_DARK),
            padding=ft.Padding.symmetric(horizontal=12, vertical=4),
            alignment=ft.Alignment(0, 0),
            tooltip="Εναλλαγή ενεργού ασθενή",
            on_click=self._open_patient_switcher_menu,
            content=self._patient_switcher_content(),
        )
        header_top_row = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            controls=[
                ft.Row(
                    spacing=10,
                    expand=True,
                    controls=[
                        ft.Container(
                            width=36,
                            height=36,
                            border_radius=10,
                            bgcolor=PRIMARY_BG,
                            border=ft.Border.all(1, PRIMARY),
                            alignment=ft.Alignment(0, 0),
                            content=ft.Icon(ft.Icons.MEDICATION_ROUNDED, color=PRIMARY_LIGHT, size=20),
                        ),
                        ft.Column(
                            spacing=1,
                            expand=True,
                            controls=[
                                ft.Row(
                                    spacing=6,
                                    controls=[
                                        ft.Text("Pharmopheleia", size=17 if is_desk else 16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                        ft.Container(
                                            bgcolor=PRIMARY_BG,
                                            border=ft.Border.all(1, PRIMARY_DARK),
                                            border_radius=6,
                                            padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                                            content=ft.Text(f"v{__version__}", size=10, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT),
                                        ),
                                    ],
                                ),
                                ft.Text(
                                    "Έξυπνη διαχείριση αγωγής, δοσολογίας & αποθέματος" if is_desk else "Αγωγή, δοσολογία & απόθεμα",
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
                    spacing=6,
                    controls=[
                        *(
                            [self.patient_switcher_btn]
                            if is_desk
                            else []
                        ),
                        ft.Container(
                            width=36,
                            height=36,
                            border_radius=10,
                            bgcolor=SURFACE_ALT,
                            border=ft.Border.all(1, BORDER_COLOR),
                            alignment=ft.Alignment(0, 0),
                            tooltip="Ανοιχτό θέμα" if self.is_dark_mode else "Σκούρο θέμα",
                            on_click=self.toggle_theme,
                            content=ft.Icon(
                                ft.Icons.LIGHT_MODE_ROUNDED if self.is_dark_mode else ft.Icons.DARK_MODE_ROUNDED,
                                color="#fbbf24" if self.is_dark_mode else "#1e293b",
                                size=20,
                            ),
                        ),
                        ft.Container(
                            width=36,
                            height=36,
                            border_radius=10,
                            bgcolor=SURFACE_ALT,
                            border=ft.Border.all(1, BORDER_COLOR),
                            alignment=ft.Alignment(0, 0),
                            tooltip="Βοήθεια",
                            visible=not is_desk,
                            on_click=self._open_help_mobile,
                            content=ft.Icon(
                                ft.Icons.HELP_OUTLINE_ROUNDED,
                                color=TEXT_PRIMARY,
                                size=20,
                            ),
                        ),
                        ft.Button(
                            content=ft.Row(
                                spacing=4,
                                tight=True,
                                controls=[
                                    ft.Icon(ft.Icons.ADD_ROUNDED, size=18, color="#ffffff"),
                                    ft.Text("Νέο Φάρμακο" if is_desk else "Νέο", weight=ft.FontWeight.BOLD, color="#ffffff", size=13),
                                ],
                            ),
                            bgcolor=PRIMARY_DARK,
                            on_click=self.add_medication,
                        ),
                    ],
                ),
            ],
        )

        header = ft.Container(
            bgcolor=SURFACE,
            border=ft.Border.only(bottom=ft.BorderSide(1, BORDER_COLOR)),
            padding=ft.Padding.symmetric(horizontal=20 if is_desk else 12, vertical=12 if is_desk else 8),
            content=header_top_row
            if is_desk
            else ft.Column(
                spacing=8,
                controls=[
                    header_top_row,
                    ft.Row(
                        alignment=ft.MainAxisAlignment.START,
                        controls=[self.patient_switcher_btn],
                    ),
                ],
            ),
        )

        self.nav_rail = ft.NavigationRail(
            selected_index=self.current_nav_index if self.current_nav_index < 7 else 0,
            label_type=ft.NavigationRailLabelType.ALL,
            bgcolor=SURFACE,
            indicator_color=PRIMARY_BG,
            min_width=88,
            on_change=self.nav_changed,
            destinations=[
                ft.NavigationRailDestination(
                    icon=ft.Icons.MEDICATION_OUTLINED,
                    selected_icon=ft.Icons.MEDICATION_ROUNDED,
                    label="Φάρμακα",
                ),
                ft.NavigationRailDestination(
                    icon=ft.Icons.BADGE_OUTLINED,
                    selected_icon=ft.Icons.BADGE_ROUNDED,
                    label="Καρτέλα",
                ),
                ft.NavigationRailDestination(
                    icon=ft.Icons.CALENDAR_MONTH_OUTLINED,
                    selected_icon=ft.Icons.CALENDAR_MONTH_ROUNDED,
                    label="Ημερολόγιο",
                ),
                ft.NavigationRailDestination(
                    icon=ft.Icons.TIMELINE_OUTLINED,
                    selected_icon=ft.Icons.TIMELINE_ROUNDED,
                    label="Εξάντληση",
                ),
                ft.NavigationRailDestination(
                    icon=ft.Icons.INVENTORY_2_OUTLINED,
                    selected_icon=ft.Icons.INVENTORY_2_ROUNDED,
                    label="Απόθεμα",
                ),
                ft.NavigationRailDestination(
                    icon=ft.Icons.IMPORT_EXPORT_OUTLINED,
                    selected_icon=ft.Icons.IMPORT_EXPORT_ROUNDED,
                    label="I/O",
                ),
                ft.NavigationRailDestination(
                    icon=ft.Icons.HELP_OUTLINE_ROUNDED,
                    selected_icon=ft.Icons.HELP_ROUNDED,
                    label="Βοήθεια",
                ),
            ],
        )

        self.content = ft.Container(
            content=self.create_medications_tab(),
            expand=True,
            bgcolor=BG_DARK,
        )

        if self.is_desktop():
            root = ft.Column(
                expand=True,
                spacing=0,
                controls=[
                    header,
                    ft.Row(
                        expand=True,
                        spacing=0,
                        controls=[
                            self.nav_rail,
                            ft.VerticalDivider(width=1, color=BORDER_COLOR),
                            self.content,
                        ],
                    ),
                ],
            )
            self.page.add(root)
            self.page.window.visible = True
        else:
            self.page.navigation_bar = ft.NavigationBar(
                selected_index=self.current_nav_index if self.current_nav_index < 6 else 0,
                bgcolor=SURFACE,
                indicator_color=PRIMARY_BG,
                on_change=self.nav_changed,
                destinations=[
                    ft.NavigationBarDestination(icon=ft.Icons.MEDICATION_OUTLINED, selected_icon=ft.Icons.MEDICATION_ROUNDED, label="Φάρμακα"),
                    ft.NavigationBarDestination(icon=ft.Icons.BADGE_OUTLINED, selected_icon=ft.Icons.BADGE_ROUNDED, label="Καρτέλα"),
                    ft.NavigationBarDestination(icon=ft.Icons.CALENDAR_MONTH_OUTLINED, selected_icon=ft.Icons.CALENDAR_MONTH_ROUNDED, label="Ημερολόγιο"),
                    ft.NavigationBarDestination(icon=ft.Icons.TIMELINE_OUTLINED, selected_icon=ft.Icons.TIMELINE_ROUNDED, label="Εξάντληση"),
                    ft.NavigationBarDestination(icon=ft.Icons.INVENTORY_2_OUTLINED, selected_icon=ft.Icons.INVENTORY_2_ROUNDED, label="Απόθεμα"),
                    ft.NavigationBarDestination(icon=ft.Icons.IMPORT_EXPORT_OUTLINED, selected_icon=ft.Icons.IMPORT_EXPORT_ROUNDED, label="I/O"),
                ],
            )
            root = ft.SafeArea(
                expand=True,
                avoid_intrusions_top=True,
                avoid_intrusions_bottom=True,
                content=ft.Column(
                    expand=True,
                    spacing=0,
                    controls=[header, self.content],
                ),
            )
            self.page.add(root)
        self.page.update()

    def nav_changed(self, e):
        idx = e.control.selected_index
        self.current_nav_index = idx
        self._render_current_tab()

    def _open_help_mobile(self, e):
        self.current_nav_index = 6
        self._render_current_tab()

    def toggle_theme(self, e):
        self.is_dark_mode = not self.is_dark_mode
        database.set_setting("theme_mode", "dark" if self.is_dark_mode else "light")
        apply_palette(self.is_dark_mode)
        self.page.theme_mode = ft.ThemeMode.DARK if self.is_dark_mode else ft.ThemeMode.LIGHT
        self.page.bgcolor = BG_DARK
        self.page.theme = ft.Theme(
            color_scheme_seed=PRIMARY,
            navigation_bar_theme=ft.NavigationBarTheme(
                height=64,
                label_text_style=ft.TextStyle(size=10, weight=ft.FontWeight.W_500),
            ),
        )
        self.page.controls.clear()
        self.build()
        self._render_current_tab()

    def _render_current_tab(self):
        idx = self.current_nav_index
        if idx == 0:
            self.content.content = self.create_medications_tab()
        elif idx == 1:
            self.content.content = patient_dashboard.build_patient_dashboard(
                self, self._palette_dict(), PDF, _open_file_cross_platform
            )
        elif idx == 2:
            self.content.content = self.create_calendar_tab()
        elif idx == 3:
            self.content.content = self.create_schedule_tab()
        elif idx == 4:
            self.content.content = self.create_stock_tab()
        elif idx == 5:
            self.content.content = self.create_io_tab()
        elif idx == 6:
            self.content.content = self.create_help_tab()
        self.page.update()

    # ------------------------------------------------------------------
    # Summary Cards
    # ------------------------------------------------------------------
    def _stat_card(self, title: str, value: str, subtitle: str, icon, accent: str, bg: str) -> ft.Container:
        return ft.Container(
            col={"xs": 12, "md": 4},
            bgcolor=SURFACE,
            border=ft.Border.all(1, BORDER_COLOR),
            border_radius=12,
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            content=ft.Row(
                spacing=12,
                controls=[
                    ft.Container(
                        width=42,
                        height=42,
                        border_radius=10,
                        bgcolor=bg,
                        alignment=ft.Alignment(0, 0),
                        content=ft.Icon(icon, color=accent, size=22),
                    ),
                    ft.Column(
                        spacing=2,
                        expand=True,
                        controls=[
                            ft.Text(title, size=11, color=TEXT_SECONDARY),
                            ft.Text(value, size=17, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                            ft.Text(subtitle, size=11, color=accent, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                        ],
                    ),
                ],
            ),
        )

    def _build_summary_row(self) -> ft.Row:
        pid = self.active_patient_id
        meds = database.get_all_medications(patient_id=pid)
        earliest, depletion_list = calculations.get_depletion_info(patient_id=pid)
        today = datetime.now().date()
        cal_today = calculations.generate_month_calendar_data(today.year, today.month, patient_id=pid).get(today, [])

        low_count = sum(1 for _, _, days, _, _ in depletion_list if days <= 7)
        if earliest:
            e_name, e_date, e_days, _, _ = earliest
            e_title = e_name
            e_sub = "Εξαντλήθηκε!" if e_days <= 0 else f"Σε {e_days:.0f} ημέρες ({e_date.strftime('%d/%m')})"
            e_color = RED if e_days <= 3 else (AMBER if e_days <= 7 else PRIMARY_LIGHT)
            e_bg = RED_BG if e_days <= 3 else (AMBER_BG if e_days <= 7 else PRIMARY_BG)
        else:
            e_title = "Κανένα"
            e_sub = "Προσθέστε δοσολογία"
            e_color = TEXT_SECONDARY
            e_bg = SURFACE_ALT

        active_count = sum(1 for m in meds if (bool(m[23]) if len(m) > 23 else True))
        return ft.ResponsiveRow(
            spacing=12,
            run_spacing=10,
            controls=[
                self._stat_card(
                    "Σύνολο Φαρμάκων",
                    str(active_count),
                    f"{len(cal_today)} προγραμματισμένα σήμερα" + (f" • {len(meds) - active_count} ανενεργά" if len(meds) > active_count else ""),
                    ft.Icons.MEDICATION_ROUNDED,
                    PRIMARY_LIGHT,
                    PRIMARY_BG,
                ),
                self._stat_card(
                    "Επόμενη Εξάντληση",
                    e_title,
                    e_sub,
                    ft.Icons.EVENT_AVAILABLE_ROUNDED,
                    e_color,
                    e_bg,
                ),
                self._stat_card(
                    "Χαμηλό Απόθεμα (≤7 ημ.)",
                    str(low_count),
                    "Χρειάζονται αναπλήρωση" if low_count else "Όλα σε επάρκεια",
                    ft.Icons.WARNING_AMBER_ROUNDED if low_count else ft.Icons.CHECK_CIRCLE_ROUNDED,
                    AMBER if low_count else PRIMARY_LIGHT,
                    AMBER_BG if low_count else PRIMARY_BG,
                ),
            ],
        )

    # ------------------------------------------------------------------
    # Tab 0: Medications
    # ------------------------------------------------------------------
    def create_medications_tab(self):
        search_field = ft.TextField(
            hint_text="Αναζήτηση φαρμάκου ή τύπου...",
            value=self.search_query,
            prefix_icon=ft.Icons.SEARCH_ROUNDED,
            width=300 if self.is_desktop() else 320,
            height=40,
            text_size=13,
            bgcolor=SURFACE,
            border=ft.OutlineInputBorder(
                border_radius=10,
                side=ft.BorderSide(1, BORDER_COLOR),
            ),
            on_change=self._on_search_change,
        )

        cond_options = [ft.dropdown.Option("all", "Όλες οι παθήσεις")]
        for cd in database.get_conditions(patient_id=self.active_patient_id):
            cond_options.append(ft.dropdown.Option(str(cd["id"]), cd["name"]))
        cond_filter_dd = ft.Dropdown(
            label="Πάθηση",
            value=str(self.condition_filter_id) if self.condition_filter_id else "all",
            width=210,
            border=ft.OutlineInputBorder(
                border_radius=10,
                side=ft.BorderSide(1, BORDER_COLOR),
            ),
            options=cond_options,
        )

        def on_cond_filter(ev):
            val = cond_filter_dd.value
            self.condition_filter_id = int(val) if val and val != "all" else None
            self.load_medications()

        cond_filter_dd.on_change = on_cond_filter

        btn_row = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            wrap=True,
            run_spacing=8,
            controls=[
                ft.Row(spacing=8, wrap=True, controls=[search_field, cond_filter_dd]),
                ft.Row(
                    spacing=8,
                    wrap=True,
                    controls=[
                        ft.Button(
                            content="Επεξεργασία",
                            icon=ft.Icons.EDIT_ROUNDED,
                            bgcolor=SURFACE_ALT,
                            color=TEXT_PRIMARY,
                            on_click=self.edit_or_delete_medication,
                        ),
                        ft.Button(
                            content="+1 Κουτί",
                            icon=ft.Icons.ADD_BOX_ROUNDED,
                            bgcolor=PRIMARY_BG,
                            color=PRIMARY_LIGHT,
                            on_click=self.quick_add_box,
                        ),
                        ft.Button(
                            content="Ανανέωση",
                            icon=ft.Icons.REFRESH_ROUNDED,
                            bgcolor=SURFACE_ALT,
                            color=TEXT_PRIMARY,
                            on_click=self.load_medications,
                        ),
                    ],
                ),
            ],
        )

        self.med_table = ft.DataTable(
            heading_row_color=SURFACE_ALT,
            data_row_min_height=48,
            data_row_max_height=60,
            column_spacing=18,
            columns=[
                ft.DataColumn(ft.Text("Όνομα", size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
                ft.DataColumn(ft.Text("Τύπος", size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
                ft.DataColumn(ft.Text("Κουτιά / Τεμ.", size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
                ft.DataColumn(ft.Text("Υπόλοιπο", size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
                ft.DataColumn(ft.Text("Δόση / Φορά", size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
                ft.DataColumn(ft.Text("Πότε & Συχνότητα", size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
                ft.DataColumn(ft.Text("Κατάσταση", size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
            ],
            rows=[],
        )

        self.summary_row = self._build_summary_row()
        self.load_medications(update_page=False)

        is_desk = self.is_desktop()
        return ft.Container(
            padding=18 if is_desk else 12,
            expand=True,
            content=ft.Column(
                expand=True,
                spacing=14,
                scroll=ft.ScrollMode.AUTO if not is_desk else None,
                controls=[
                    self.summary_row,
                    btn_row,
                    ft.Text(
                        "Κάντε κλικ σε οποιαδήποτε γραμμή για επεξεργασία δοσολογίας, συχνότητας ή αποθέματος.",
                        size=11,
                        italic=True,
                        color=TEXT_MUTED,
                    ),
                    ft.Container(
                        expand=is_desk,
                        bgcolor=SURFACE,
                        border=ft.Border.all(1, BORDER_COLOR),
                        border_radius=12,
                        padding=8,
                        content=ft.Column(
                            controls=[
                                ft.Row(
                                    controls=[self.med_table],
                                    scroll=ft.ScrollMode.AUTO,
                                )
                            ],
                            scroll=ft.ScrollMode.AUTO if is_desk else None,
                            expand=is_desk,
                        ),
                    ),
                ],
            ),
        )

    def _on_search_change(self, e):
        self.search_query = (e.control.value or "").strip().lower()
        self.load_medications()

    def load_medications(self, e=None, update_page: bool = True):
        if self.med_table is None:
            return
        self.med_table.rows.clear()
        meds = database.get_all_medications(patient_id=self.active_patient_id)
        today = datetime.now().date()

        for med in meds:
            info = calculations._parse_med_record(med)
            if self.condition_filter_id is not None and info["condition_id"] != self.condition_filter_id:
                continue
            if self.search_query:
                if (
                    self.search_query not in info["name"].lower()
                    and self.search_query not in info["type"].lower()
                    and self.search_query not in info["condition_name"].lower()
                    and self.search_query not in info["patient_name"].lower()
                ):
                    continue

            live_balance = calculations.compute_current_stock(info, today)
            per_taken = info["per_day_when_taken"]
            if not info.get("is_active", True):
                status_text, status_fg, status_bg = "Ανενεργό", TEXT_MUTED, SURFACE_ALT
            elif per_taken > 0:
                if live_balance <= 0:
                    status_text, status_fg, status_bg = "Εξαντλήθηκε", RED, RED_BG
                else:
                    # Estimate days left
                    daily_eq = info["daily_equivalent"] or per_taken
                    days_left = live_balance / daily_eq
                    if days_left <= 3:
                        status_text, status_fg, status_bg = f"{days_left:.0f} ημ. (Κρίσιμο)", RED, RED_BG
                    elif days_left <= 7:
                        status_text, status_fg, status_bg = f"{days_left:.0f} ημ. (Χαμηλό)", AMBER, AMBER_BG
                    else:
                        status_text, status_fg, status_bg = f"{days_left:.0f} ημ. (OK)", PRIMARY_LIGHT, PRIMARY_BG
            else:
                status_text, status_fg, status_bg = "Χωρίς δόση", TEXT_SECONDARY, SURFACE_ALT

            freq_label = calculations.format_frequency_label(info["frequency_type"], info["frequency_value"])
            times_str = ", ".join(info["schedule_times"])
            when_summary = f"{times_str}\n{freq_label}"
            if info["meal_relation"] and info["meal_relation"] != "Οποτεδήποτε":
                when_summary += f" • {info['meal_relation']}"

            dose_str = f"{calculations.format_qty(info['dose_amount'])} / φορά"

            name_controls = [ft.Text(info["name"], size=12, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)]
            if self.active_patient_id is None:
                name_controls.append(
                    ft.Container(
                        bgcolor=SURFACE_ALT,
                        border=ft.Border.all(1, info["patient_color"]),
                        border_radius=6,
                        padding=ft.Padding.symmetric(horizontal=5, vertical=1),
                        content=ft.Text(info["patient_name"], size=9, weight=ft.FontWeight.BOLD, color=info["patient_color"]),
                    )
                )
            if info["condition_name"]:
                name_controls.append(
                    ft.Text(info["condition_name"], size=10, color=TEXT_MUTED)
                )

            row = ft.DataRow(
                selected=(info["id"] == self.selected_med_id),
                cells=[
                    ft.DataCell(ft.Column(spacing=2, alignment=ft.MainAxisAlignment.CENTER, controls=name_controls)),
                    ft.DataCell(ft.Text(info["type"], size=12, color=TEXT_SECONDARY)),
                    ft.DataCell(ft.Text(f"{info['boxes']} κ. + {calculations.format_qty(info['pieces'])}", size=12, color=TEXT_PRIMARY)),
                    ft.DataCell(ft.Text(f"{calculations.format_qty(live_balance)} τεμ.", size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
                    ft.DataCell(ft.Text(dose_str, size=12, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY)),
                    ft.DataCell(ft.Text(when_summary, size=11, color=TEXT_SECONDARY)),
                    ft.DataCell(
                        ft.Container(
                            bgcolor=status_bg,
                            border=ft.Border.all(1, status_fg),
                            border_radius=8,
                            padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                            content=ft.Text(status_text, size=11, weight=ft.FontWeight.BOLD, color=status_fg),
                        )
                    ),
                ],
                on_select_change=self.on_med_row_click,
                data=info,
            )
            self.med_table.rows.append(row)

        if self.summary_row is not None and update_page:
            new_summary = self._build_summary_row()
            self.summary_row.controls = new_summary.controls

        if update_page:
            self.page.update()

    def on_med_row_click(self, e):
        if e.control.data:
            info = e.control.data
            self.selected_med_id = info["id"]
            self.open_medication_dialog(med_info=info)

    def add_medication(self, e):
        self.open_medication_dialog(med_info=None)

    def edit_or_delete_medication(self, e):
        if not self.selected_med_id:
            self.show_warning("Πατήστε σε μια γραμμή του πίνακα για επεξεργασία/διαγραφή.")
            return
        for med in database.get_all_medications():
            if med[0] == self.selected_med_id:
                self.open_medication_dialog(med_info=calculations._parse_med_record(med))
                return
        self.show_warning("Δεν βρέθηκε το επιλεγμένο φάρμακο.")

    def quick_add_box(self, e):
        if not self.selected_med_id:
            self.show_warning("Επιλέξτε πρώτα ένα φάρμακο από τον πίνακα.")
            return
        for med in database.get_all_medications():
            if med[0] == self.selected_med_id:
                info = calculations._parse_med_record(med)
                current_bal = calculations.compute_current_stock(info, datetime.now().date())
                new_total = current_bal + info["ppb"]
                if info["ppb"] > 0:
                    new_boxes = int(new_total // info["ppb"])
                    new_pieces = round(new_total - (new_boxes * info["ppb"]), 2)
                else:
                    new_boxes = info["boxes"] + 1
                    new_pieces = info["pieces"]
                database.update_stock(info["id"], new_boxes, new_pieces)
                self.load_medications()
                self.show_success(f"Προστέθηκε 1 κουτί στο «{info['name']}».")
                return

    def open_medication_dialog(self, med_info: dict | None = None):
        is_edit = med_info is not None
        title = "Επεξεργασία Φαρμάκου" if is_edit else "Νέο Φάρμακο & Δοσολογία"

        patients = database.get_all_patients()
        if is_edit:
            init_pid = med_info["patient_id"] if med_info.get("patient_id") else 0
        else:
            init_pid = self.active_patient_id if self.active_patient_id is not None else database.get_default_patient_id()
        patient_dd = ft.Dropdown(
            label="Ασθενής / Προορισμός",
            value=str(init_pid),
            width=250,
            border=ft.OutlineInputBorder(border_radius=8),
            options=[ft.dropdown.Option("0", "Κοινό Απόθεμα (Χωρίς ασθενή)")]
            + [ft.dropdown.Option(str(p["id"]), p["name"]) for p in patients],
        )

        init_cid = str(med_info["condition_id"]) if (is_edit and med_info.get("condition_id")) else "none"
        condition_dd = ft.Dropdown(
            label="Πάθηση (προαιρετικό)",
            value=init_cid,
            width=250,
            border=ft.OutlineInputBorder(border_radius=8),
            options=[],
        )

        def refresh_condition_options(pid_val: int, keep_current: bool = False):
            opts = [ft.dropdown.Option("none", "Χωρίς πάθηση")]
            conds = database.get_conditions(patient_id=pid_val if pid_val > 0 else None)
            for cd in conds:
                suffix = " (Χρόνια)" if cd["is_chronic"] else f" ({cd['status']})"
                opts.append(ft.dropdown.Option(str(cd["id"]), f"{cd['name']}{suffix}"))
            condition_dd.disabled = False
            condition_dd.options = opts
            valid_vals = {o.key for o in opts}
            if not keep_current or condition_dd.value not in valid_vals:
                condition_dd.value = "none"

        refresh_condition_options(init_pid, keep_current=True)

        is_active_sw = ft.Switch(
            label="Ενεργή αγωγή (σε χρήση)",
            tooltip="Απενεργοποιήστε για παύση χωρίς απώλεια δοσολογίας",
            value=med_info.get("is_active", True) if is_edit else True,
        )

        name_field = ft.TextField(
            label="Όνομα φαρμάκου",
            value=med_info["name"] if is_edit else "",
            autofocus=True,
            width=340,
            border=ft.OutlineInputBorder(border_radius=8),
        )
        type_field = ft.TextField(
            label="Τύπος / Κατηγορία (π.χ. Δισκίο, Καρδιολογικό)",
            value=med_info["type"] if is_edit else "Δισκίο",
            border=ft.OutlineInputBorder(border_radius=8),
        )
        ppb_field = ft.TextField(
            label="Τεμάχια / Κουτί",
            value=str(med_info["ppb"]) if is_edit else "30",
            keyboard_type=ft.KeyboardType.NUMBER,
            width=145,
            border=ft.OutlineInputBorder(border_radius=8),
        )
        boxes_field = ft.TextField(
            label="Κουτιά",
            value=str(med_info["boxes"]) if is_edit else "1",
            keyboard_type=ft.KeyboardType.NUMBER,
            width=115,
            border=ft.OutlineInputBorder(border_radius=8),
        )
        pieces_field = ft.TextField(
            label="Επιπλέον τεμ.",
            value=str(med_info["pieces"]) if is_edit else "0",
            keyboard_type=ft.KeyboardType.NUMBER,
            width=130,
            border=ft.OutlineInputBorder(border_radius=8),
        )

        init_dose = med_info["dose_amount"] if is_edit else 1.0
        dose_field = ft.TextField(
            label="Ποσότητα κάθε φορά (π.χ. 0.5, 1, 1.5, 2)",
            value=f"{init_dose:g}",
            keyboard_type=ft.KeyboardType.NUMBER,
            width=260,
            border=ft.OutlineInputBorder(border_radius=8),
        )

        selected_times = set(med_info["schedule_times"] if is_edit else ["Πρωί"])
        init_freq_type = med_info["frequency_type"] if is_edit else "daily"
        init_freq_val = med_info["frequency_value"] if is_edit else "1"
        init_meal = med_info["meal_relation"] if is_edit else "Οποτεδήποτε"

        selected_weekdays = set()
        if init_freq_type == "weekdays":
            selected_weekdays = {int(x.strip()) for x in init_freq_val.split(",") if x.strip().isdigit()}

        every_n_field = ft.TextField(
            label="Κάθε πόσες ημέρες",
            value=init_freq_val if init_freq_type == "every_n_days" else "2",
            keyboard_type=ft.KeyboardType.NUMBER,
            width=170,
            visible=(init_freq_type == "every_n_days"),
            border=ft.OutlineInputBorder(border_radius=8),
        )

        preview_text = ft.Text("", size=12, weight=ft.FontWeight.W_600, color=PRIMARY_LIGHT)

        freq_dropdown = ft.Dropdown(
            label="Συχνότητα χορήγησης",
            value=init_freq_type,
            width=240,
            border=ft.OutlineInputBorder(border_radius=8),
            options=[
                ft.dropdown.Option("daily", "Καθημερινά"),
                ft.dropdown.Option("every_n_days", "Κάθε Χ ημέρες (π.χ. μέρα παρά μέρα)"),
                ft.dropdown.Option("weekdays", "Συγκεκριμένες ημέρες εβδομάδας"),
            ],
        )

        meal_dropdown = ft.Dropdown(
            label="Σχέση με φαγητό",
            value=init_meal if init_meal in MEAL_RELATIONS else "Οποτεδήποτε",
            width=200,
            border=ft.OutlineInputBorder(border_radius=8),
            options=[ft.dropdown.Option(m, m) for m in MEAL_RELATIONS],
        )

        def update_preview():
            try:
                d_amt = _parse_float(dose_field.value, 0.0)
            except ValueError:
                d_amt = 0.0
            times_list = [t for t in calculations.TIME_SLOTS_ORDER if t in selected_times]
            ftype = freq_dropdown.value or "daily"
            if ftype == "every_n_days":
                fval = every_n_field.value or "2"
            elif ftype == "weekdays":
                fval = ",".join(str(i) for i in sorted(selected_weekdays))
            else:
                fval = "1"
            daily_eq = database._compute_daily_equivalent(d_amt, ",".join(times_list), ftype, fval)
            times_lbl = ", ".join(times_list) if times_list else "Καμία ώρα"
            freq_lbl = calculations.format_frequency_label(ftype, fval)
            preview_text.value = (
                f"Σύνοψη: {calculations.format_qty(d_amt)} × {max(1, len(times_list))} φορά/ές "
                f"({times_lbl}) • {freq_lbl}  ≈  {daily_eq:.2f} / ημέρα"
            )

        def make_dose_chip(label: str, val: float):
            return ft.OutlinedButton(
                content=label,
                on_click=lambda e: (
                    setattr(dose_field, "value", f"{val:g}"),
                    update_preview(),
                    self.page.update(),
                ),
            )

        time_chips: dict[str, ft.Container] = {}

        def toggle_time(slot: str):
            if slot in selected_times and len(selected_times) > 1:
                selected_times.remove(slot)
            elif slot not in selected_times:
                selected_times.add(slot)
            chip = time_chips[slot]
            active = slot in selected_times
            chip.bgcolor = PRIMARY_BG if active else SURFACE_ALT
            chip.border = ft.Border.all(1, PRIMARY if active else BORDER_COLOR)
            chip.content.color = PRIMARY_LIGHT if active else TEXT_SECONDARY
            update_preview()
            self.page.update()

        for slot in calculations.TIME_SLOTS_ORDER:
            active = slot in selected_times
            time_chips[slot] = ft.Container(
                bgcolor=PRIMARY_BG if active else SURFACE_ALT,
                border=ft.Border.all(1, PRIMARY if active else BORDER_COLOR),
                border_radius=8,
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                on_click=lambda e, s=slot: toggle_time(s),
                content=ft.Text(slot, size=12, weight=ft.FontWeight.W_600, color=PRIMARY_LIGHT if active else TEXT_SECONDARY),
            )

        weekday_chips: dict[int, ft.Container] = {}

        def toggle_weekday(day_idx: int):
            if day_idx in selected_weekdays:
                selected_weekdays.remove(day_idx)
            else:
                selected_weekdays.add(day_idx)
            chip = weekday_chips[day_idx]
            active = day_idx in selected_weekdays
            chip.bgcolor = PRIMARY_BG if active else SURFACE_ALT
            chip.border = ft.Border.all(1, PRIMARY if active else BORDER_COLOR)
            chip.content.color = PRIMARY_LIGHT if active else TEXT_SECONDARY
            update_preview()
            self.page.update()

        for idx, dname in enumerate(calculations.WEEKDAY_NAMES_SHORT):
            active = idx in selected_weekdays
            weekday_chips[idx] = ft.Container(
                bgcolor=PRIMARY_BG if active else SURFACE_ALT,
                border=ft.Border.all(1, PRIMARY if active else BORDER_COLOR),
                border_radius=8,
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                on_click=lambda e, i=idx: toggle_weekday(i),
                content=ft.Text(dname, size=12, weight=ft.FontWeight.W_600, color=PRIMARY_LIGHT if active else TEXT_SECONDARY),
            )

        weekdays_row = ft.Row(
            spacing=6,
            wrap=True,
            visible=(init_freq_type == "weekdays"),
            controls=list(weekday_chips.values()),
        )

        def on_freq_change(e):
            ftype = freq_dropdown.value
            every_n_field.visible = ftype == "every_n_days"
            weekdays_row.visible = ftype == "weekdays"
            update_preview()
            self.page.update()

        # Active ingredients state & real-time safety banner
        med_ingredients: list[dict] = (
            database.get_medication_ingredients(med_info["id"]) if is_edit else []
        )
        ing_chips_row = ft.Row(spacing=6, wrap=True)
        safety_banner_col = ft.Column(spacing=4, visible=False)
        safety_banner = ft.Container(
            bgcolor=RED_BG,
            border=ft.Border.all(1, RED),
            border_radius=8,
            padding=10,
            visible=False,
            content=safety_banner_col,
        )

        ing_name_tf = ft.TextField(
            label="Δραστική ουσία (π.χ. Ticagrelor)",
            width=220,
            border=ft.OutlineInputBorder(border_radius=8),
        )
        ing_str_tf = ft.TextField(
            label="Περιεκτ.",
            width=95,
            keyboard_type=ft.KeyboardType.NUMBER,
            border=ft.OutlineInputBorder(border_radius=8),
        )
        ing_unit_dd = ft.Dropdown(
            label="Μονάδα",
            value="mg",
            width=90,
            border=ft.OutlineInputBorder(border_radius=8),
            options=[
                ft.dropdown.Option("mg", "mg"),
                ft.dropdown.Option("mcg", "mcg"),
                ft.dropdown.Option("g", "g"),
                ft.dropdown.Option("ml", "ml"),
                ft.dropdown.Option("IU", "IU"),
            ],
        )

        def refresh_safety_banner():
            pid_now = int(patient_dd.value if patient_dd.value is not None else init_pid)
            if pid_now == 0:
                safety_banner_col.controls.clear()
                safety_banner.visible = False
                safety_banner_col.visible = False
                return []
            bname = (name_field.value or "").strip()
            excl_id = med_info["id"] if is_edit else None

            # Use local dictionary fallback for live safety check if ingredients list is empty
            check_ings = list(med_ingredients)
            inferred_class = ""
            if not check_ings and bname:
                loc = pharma_kb.lookup_drug_local(bname)
                if loc:
                    check_ings = loc["ingredients"]
                    inferred_class = loc.get("drug_class", "")

            allergy_hits = pharma_kb.check_allergy_conflicts(pid_now, bname, check_ings, inferred_class)
            dup_hits = pharma_kb.check_duplicate_ingredients(pid_now, check_ings, exclude_med_id=excl_id)
            ddi_hits = pharma_kb.check_patient_interactions(
                pid_now,
                extra_med_name=bname or "Νέο Φάρμακο",
                extra_ingredients=check_ings,
                exclude_med_id=excl_id,
            )
            food_hits = pharma_kb.check_patient_food_interactions(
                pid_now,
                extra_med_name=bname or "Νέο Φάρμακο",
                extra_ingredients=check_ings,
                exclude_med_id=excl_id,
            )

            safety_banner_col.controls.clear()
            for c in allergy_hits:
                safety_banner_col.controls.append(
                    ft.Text(f"ΠΡΟΣΟΧΗ ΑΛΛΕΡΓΙΑ ({c['severity']}): {c['reason']}", size=12, weight=ft.FontWeight.BOLD, color=RED)
                )
            for d in dup_hits:
                safety_banner_col.controls.append(
                    ft.Text(f"ΔΙΠΛΗ ΔΡΑΣΤΙΚΗ: Η ουσία {d['ingredient']} υπάρχει ήδη στο «{d['other_med_name']}».", size=12, weight=ft.FontWeight.BOLD, color=AMBER)
                )
            for ix in ddi_hits:
                ix_c = RED if ix["severity"] == "major" else AMBER
                safety_banner_col.controls.append(
                    ft.Text(
                        f"ΑΛΛΗΛΕΠΙΔΡΑΣΗ [{ix['severity'].upper()}] με {ix['med_a'] if ix['med_b'] == (bname or 'Νέο Φάρμακο') else ix['med_b']}: {ix['description']} ({ix['recommendation']})",
                        size=11,
                        weight=ft.FontWeight.BOLD,
                        color=ix_c,
                    )
                )
            for fx in food_hits:
                if fx["med_name"] != (bname or "Νέο Φάρμακο"):
                    continue
                fx_c = RED if fx["severity"] == "major" else AMBER
                safety_banner_col.controls.append(
                    ft.Text(
                        f"🍽️ ΑΠΑΓΟΡΕΥΣΗ / ΠΡΟΣΟΧΗ ΤΡΟΦΗΣ ({fx['food']}): {fx['description']} ({fx['recommendation']})",
                        size=11,
                        weight=ft.FontWeight.BOLD,
                        color=fx_c,
                    )
                )

            has_any = bool(safety_banner_col.controls)
            has_danger = bool(
                allergy_hits
                or any(ix["severity"] == "major" for ix in ddi_hits)
                or any(fx["severity"] == "major" and fx["med_name"] == (bname or "Νέο Φάρμακο") for fx in food_hits)
            )
            safety_banner.visible = has_any
            safety_banner_col.visible = has_any
            safety_banner.bgcolor = RED_BG if has_danger else AMBER_BG
            safety_banner.border = ft.Border.all(1, RED if has_danger else AMBER)
            return allergy_hits

        def refresh_ing_chips():
            ing_chips_row.controls.clear()
            for idx, item in enumerate(med_ingredients):
                lbl = f"{item['name_en']} {item.get('strength', '')}{item.get('unit', 'mg')}".strip()
                ing_chips_row.controls.append(
                    ft.Container(
                        bgcolor=PRIMARY_BG,
                        border=ft.Border.all(1, PRIMARY_DARK),
                        border_radius=8,
                        padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                        content=ft.Row(
                            spacing=4,
                            tight=True,
                            controls=[
                                ft.Text(lbl, size=11, weight=ft.FontWeight.W_600, color=PRIMARY_LIGHT),
                                ft.IconButton(
                                    icon=ft.Icons.CLOSE_ROUNDED,
                                    icon_size=14,
                                    icon_color=RED,
                                    on_click=lambda ev, i=idx: (
                                        med_ingredients.pop(i),
                                        refresh_ing_chips(),
                                        refresh_safety_banner(),
                                        self.page.update(),
                                    ),
                                ),
                            ],
                        ),
                    )
                )
            if not med_ingredients:
                ing_chips_row.controls.append(
                    ft.Text("Δεν έχουν προστεθεί δραστικές ουσίες.", size=11, italic=True, color=TEXT_MUTED)
                )

        def add_manual_ingredient(ev):
            nm = (ing_name_tf.value or "").strip()
            if not nm:
                self.show_warning("Εισάγετε όνομα δραστικής ουσίας.")
                return
            med_ingredients.append(
                {
                    "name_en": nm,
                    "name_el": "",
                    "strength": (ing_str_tf.value or "").strip(),
                    "unit": ing_unit_dd.value or "mg",
                    "drug_class": "",
                }
            )
            ing_name_tf.value = ""
            ing_str_tf.value = ""
            refresh_ing_chips()
            refresh_safety_banner()
            self.page.update()

        lookup_btn = ft.Button(
            content="Αναζήτηση Δραστικών",
            icon=ft.Icons.CLOUD_DOWNLOAD_ROUNDED,
            bgcolor=SURFACE_ALT,
            color=PRIMARY_LIGHT,
        )

        async def do_lookup_drug(ev):
            q = (name_field.value or "").strip()
            if not q:
                self.show_warning("Γράψτε πρώτα το όνομα του φαρμάκου.")
                return
            lookup_btn.disabled = True
            self.page.update()
            try:
                res = await asyncio.to_thread(pharma_kb.lookup_drug_online, q)
                if res and res.get("ingredients"):
                    med_ingredients.clear()
                    med_ingredients.extend(res["ingredients"])
                    if res.get("drug_class") and (not type_field.value or type_field.value == "Δισκίο"):
                        type_field.value = res["drug_class"]
                    refresh_ing_chips()
                    refresh_safety_banner()
                    self.show_success(f"Βρέθηκαν {len(med_ingredients)} δραστικές ({res.get('source', 'Βάση')}).")
                else:
                    self.show_warning("Δεν βρέθηκαν δραστικές ουσίες. Προσθέστε χειροκίνητα.")
            except Exception as ex:
                self.show_error(f"Σφάλμα αναζήτησης: {ex}")
            finally:
                lookup_btn.disabled = False
                self.page.update()

        lookup_btn.on_click = do_lookup_drug

        def on_patient_change(ev):
            pid_now = int(patient_dd.value or init_pid)
            refresh_condition_options(pid_now, keep_current=False)
            refresh_safety_banner()
            self.page.update()

        patient_dd.on_change = on_patient_change

        med_sugg_col = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO)
        med_sugg_box = ft.Container(
            bgcolor=SURFACE_ALT,
            border=ft.Border.all(1, BORDER_COLOR),
            border_radius=8,
            padding=6,
            height=130,
            visible=False,
            content=med_sugg_col,
        )

        def select_med_suggestion(item: dict):
            name_field.value = item["name"]
            if item.get("drug_class") and (not type_field.value or type_field.value == "Δισκίο"):
                type_field.value = item["drug_class"]
            if item.get("ingredients"):
                med_ingredients.clear()
                med_ingredients.extend(item["ingredients"])
                refresh_ing_chips()
            med_sugg_box.visible = False
            refresh_safety_banner()
            self.page.update()

        def on_med_name_change(ev):
            q = (name_field.value or "").strip()
            med_sugg_col.controls.clear()
            if len(q) >= 2:
                matches = pharma_kb.search_med_catalog(q, limit=8)
                for item in matches:
                    med_sugg_col.controls.append(
                        ft.Container(
                            bgcolor=SURFACE,
                            border=ft.Border.all(1, BORDER_COLOR),
                            border_radius=6,
                            padding=ft.Padding.symmetric(horizontal=8, vertical=5),
                            on_click=lambda e2, it=item: select_med_suggestion(it),
                            content=ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(item["name"], size=12, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ft.Text(item["sub"], size=10, color=PRIMARY_LIGHT, expand=True, text_align=ft.TextAlign.RIGHT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                ],
                            ),
                        )
                    )
                med_sugg_box.visible = bool(matches)
            else:
                med_sugg_box.visible = False
            refresh_safety_banner()
            self.page.update()

        name_field.on_change = on_med_name_change

        refresh_ing_chips()
        refresh_safety_banner()

        freq_dropdown.on_change = on_freq_change
        dose_field.on_change = lambda e: (update_preview(), self.page.update())
        every_n_field.on_change = lambda e: (update_preview(), self.page.update())
        update_preview()

        def _commit_save(name, typ, ppb, boxes, pieces, dose_amt, times_str, ftype, fval, meal_rel, pid_now, cid_now, is_act):
            if is_edit:
                database.update_medication(
                    med_info["id"],
                    name,
                    typ,
                    ppb,
                    boxes,
                    pieces,
                    dose_amount=dose_amt,
                    schedule_times=times_str,
                    frequency_type=ftype,
                    frequency_value=fval,
                    meal_relation=meal_rel,
                    patient_id=pid_now,
                    condition_id=cid_now,
                    ingredients=med_ingredients,
                    is_active=is_act,
                )
            else:
                database.add_medication(
                    name,
                    typ,
                    ppb,
                    boxes,
                    pieces,
                    dose_amount=dose_amt,
                    schedule_times=times_str,
                    frequency_type=ftype,
                    frequency_value=fval,
                    meal_relation=meal_rel,
                    patient_id=pid_now,
                    condition_id=cid_now,
                    ingredients=med_ingredients,
                    is_active=is_act,
                )

            self._render_current_tab()
            self.show_success(f"Αποθηκεύτηκε το «{name}».")

        def save_medication(e):
            name = (name_field.value or "").strip()
            typ = (type_field.value or "").strip()
            if not name or not typ:
                self.show_warning("Το όνομα και ο τύπος είναι υποχρεωτικά.")
                return
            try:
                ppb = int(ppb_field.value or 0)
                boxes = int(boxes_field.value or 0)
                pieces = _parse_float(pieces_field.value, 0.0)
                dose_amt = _parse_float(dose_field.value, 0.0)
            except ValueError:
                self.show_error("Παρακαλώ εισάγετε έγκυρους αριθμούς (π.χ. 0.5 ή 1).")
                return

            if dose_amt < 0 or pieces < 0 or boxes < 0 or ppb < 0:
                self.show_error("Οι τιμές δεν μπορούν να είναι αρνητικές.")
                return

            times_list = [t for t in calculations.TIME_SLOTS_ORDER if t in selected_times]
            times_str = ",".join(times_list) if times_list else "Πρωί"

            ftype = freq_dropdown.value or "daily"
            if ftype == "every_n_days":
                try:
                    n_val = max(1, int(every_n_field.value or 2))
                except ValueError:
                    self.show_error("Εισάγετε έγκυρο ακέραιο αριθμό ημερών.")
                    return
                fval = str(n_val)
            elif ftype == "weekdays":
                if not selected_weekdays:
                    self.show_warning("Επιλέξτε τουλάχιστον μία ημέρα εβδομάδας.")
                    return
                fval = ",".join(str(i) for i in sorted(selected_weekdays))
            else:
                fval = "1"

            meal_rel = meal_dropdown.value or "Οποτεδήποτε"
            pid_now = int(patient_dd.value or init_pid)
            cid_now = int(condition_dd.value) if condition_dd.value and condition_dd.value != "none" else None
            is_act = bool(is_active_sw.value)

            allergy_hits = refresh_safety_banner() if is_act else []
            if allergy_hits:
                reasons = "\n".join(f"• {c['reason']} ({c['severity']})" for c in allergy_hits)

                def confirm_anyway(ev):
                    self.page.pop_dialog()
                    _commit_save(name, typ, ppb, boxes, pieces, dose_amt, times_str, ftype, fval, meal_rel, pid_now, cid_now, is_act)

                warn_dlg = ft.AlertDialog(
                    modal=True,
                    title=ft.Text("ΠΡΟΕΙΔΟΠΟΙΗΣΗ ΑΛΛΕΡΓΙΑΣ", weight=ft.FontWeight.BOLD, color=RED),
                    bgcolor=SURFACE,
                    content=ft.Text(
                        f"Ο ασθενής έχει δηλωμένη αλλεργία:\n{reasons}\n\nΘέλετε σίγουρα να αποθηκεύσετε αυτό το φάρμακο;"
                    ),
                    actions=[
                        ft.TextButton(content="Αποθήκευση παρ' όλα αυτά", style=ft.ButtonStyle(color=RED), on_click=confirm_anyway),
                        ft.TextButton(content="Ακύρωση", on_click=lambda ev: self.close_dialog()),
                    ],
                )
                self.page.show_dialog(warn_dlg)
                return

            _commit_save(name, typ, ppb, boxes, pieces, dose_amt, times_str, ftype, fval, meal_rel, pid_now, cid_now, is_act)

        def cancel_form(e):
            self._render_current_tab()

        header_actions = [
            ft.Button(
                content=ft.Row(
                    spacing=4,
                    tight=True,
                    controls=[
                        ft.Icon(ft.Icons.SAVE_ROUNDED, size=16, color="#ffffff"),
                        ft.Text("Αποθήκευση", weight=ft.FontWeight.BOLD, color="#ffffff", size=12),
                    ],
                ),
                bgcolor=PRIMARY_DARK,
                on_click=save_medication,
            ),
        ]
        if is_edit:
            header_actions.insert(
                0,
                ft.IconButton(
                    icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                    icon_color=RED,
                    tooltip="Διαγραφή",
                    on_click=lambda e: self.delete_medication_from_dialog(med_info["id"]),
                ),
            )

        is_desk = self.is_desktop()
        form_body = ft.Column(
            spacing=12,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
            controls=[
                ft.Container(height=4),
                safety_banner,
                ft.Row(spacing=10, wrap=True, controls=[patient_dd, condition_dd]),
                is_active_sw,
                ft.Row(spacing=8, wrap=True, controls=[name_field, lookup_btn]),
                med_sugg_box,
                type_field,
                ft.Row(spacing=10, wrap=True, controls=[ppb_field, boxes_field, pieces_field]),
                ft.Divider(color=BORDER_COLOR),
                ft.Text("Δραστικές Ουσίες", size=13, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT),
                ing_chips_row,
                ft.Row(
                    spacing=8,
                    wrap=True,
                    controls=[
                        ing_name_tf,
                        ing_str_tf,
                        ing_unit_dd,
                        ft.Button(
                            content="+ Προσθήκη",
                            bgcolor=SURFACE_ALT,
                            color=TEXT_PRIMARY,
                            on_click=add_manual_ingredient,
                        ),
                    ],
                ),
                ft.Divider(color=BORDER_COLOR),
                ft.Text("Δοσολογία & Ποσότητα κάθε φορά", size=13, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT),
                ft.Row(
                    spacing=8,
                    wrap=True,
                    controls=[
                        dose_field,
                        make_dose_chip("½", 0.5),
                        make_dose_chip("1", 1.0),
                        make_dose_chip("1½", 1.5),
                        make_dose_chip("2", 2.0),
                    ],
                ),
                ft.Text("Πότε (Ώρες λήψης)", size=12, weight=ft.FontWeight.BOLD, color=TEXT_SECONDARY),
                ft.Row(spacing=6, wrap=True, controls=list(time_chips.values())),
                ft.Row(spacing=10, wrap=True, controls=[freq_dropdown, every_n_field]),
                weekdays_row,
                meal_dropdown,
                ft.Container(
                    bgcolor=PRIMARY_BG,
                    border=ft.Border.all(1, PRIMARY_DARK),
                    border_radius=8,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                    content=preview_text,
                ),
                ft.Container(height=12),
            ],
        )

        full_screen_editor = ft.Container(
            expand=True,
            bgcolor=BG_DARK,
            padding=18 if is_desk else 12,
            content=ft.Column(
                expand=True,
                spacing=12,
                controls=[
                    ft.Container(
                        bgcolor=SURFACE,
                        border=ft.Border.all(1, BORDER_COLOR),
                        border_radius=12,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Row(
                                    spacing=6,
                                    expand=True,
                                    controls=[
                                        ft.IconButton(
                                            icon=ft.Icons.ARROW_BACK_ROUNDED,
                                            icon_color=TEXT_PRIMARY,
                                            tooltip="Πίσω",
                                            on_click=cancel_form,
                                        ),
                                        ft.Text(
                                            title,
                                            size=15 if is_desk else 14,
                                            weight=ft.FontWeight.BOLD,
                                            color=PRIMARY_LIGHT,
                                            expand=True,
                                            max_lines=1,
                                            overflow=ft.TextOverflow.ELLIPSIS,
                                        ),
                                    ],
                                ),
                                ft.Row(spacing=4, controls=header_actions),
                            ],
                        ),
                    ),
                    ft.Container(
                        expand=True,
                        bgcolor=SURFACE,
                        border=ft.Border.all(1, BORDER_COLOR),
                        border_radius=12,
                        padding=ft.Padding.only(left=16 if is_desk else 12, right=16 if is_desk else 12, top=18, bottom=12),
                        content=form_body,
                    ),
                ],
            ),
        )
        self.content.content = full_screen_editor
        self.page.update()

    def delete_medication_from_dialog(self, med_id: int):
        def confirm_delete(e):
            database.delete_medication(med_id)
            self.selected_med_id = None
            self.page.pop_dialog()
            self._render_current_tab()
            self.show_success("Το φάρμακο διαγράφηκε.")

        confirm_dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Επιβεβαίωση Διαγραφής"),
            bgcolor=SURFACE,
            content=ft.Text("Είστε σίγουροι ότι θέλετε να διαγράψετε αυτό το φάρμακο;"),
            actions=[
                ft.TextButton(content="Ναι, Διαγραφή", style=ft.ButtonStyle(color=RED), on_click=confirm_delete),
                ft.TextButton(content="Όχι", on_click=lambda e: self.close_dialog()),
            ],
        )
        self.page.show_dialog(confirm_dialog)

    # ------------------------------------------------------------------
    # Tab 1: Monthly Medication Calendar ("Ημερολόγιο Φαρμάκων")
    # ------------------------------------------------------------------
    def create_calendar_tab(self):
        self.cal_month_label = ft.Text("", size=18, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)
        self.cal_grid_col = ft.Column(spacing=6, expand=True)
        self.cal_detail_col = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, expand=True)

        nav_bar = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            wrap=True,
            run_spacing=8,
            controls=[
                ft.Row(
                    spacing=8,
                    controls=[
                        ft.IconButton(
                            icon=ft.Icons.CHEVRON_LEFT_ROUNDED,
                            icon_color=PRIMARY_LIGHT,
                            bgcolor=SURFACE_ALT,
                            on_click=lambda e: self._shift_month(-1),
                        ),
                        self.cal_month_label,
                        ft.IconButton(
                            icon=ft.Icons.CHEVRON_RIGHT_ROUNDED,
                            icon_color=PRIMARY_LIGHT,
                            bgcolor=SURFACE_ALT,
                            on_click=lambda e: self._shift_month(1),
                        ),
                        ft.Button(
                            content="Σήμερα",
                            bgcolor=PRIMARY_BG,
                            color=PRIMARY_LIGHT,
                            on_click=self._go_today,
                        ),
                    ],
                ),
                ft.Row(
                    spacing=12,
                    controls=[
                        self._legend_dot(PRIMARY, "Προγραμματισμένη λήψη"),
                        self._legend_dot(RED, "Ημέρα εξάντλησης"),
                    ],
                ),
            ],
        )

        self._refresh_calendar(update_page=False)

        cal_grid_box = ft.Container(
            expand=3 if self.is_desktop() else False,
            bgcolor=SURFACE,
            border=ft.Border.all(1, BORDER_COLOR),
            border_radius=12,
            padding=12,
            content=self.cal_grid_col,
        )
        cal_detail_box = ft.Container(
            expand=2 if self.is_desktop() else False,
            bgcolor=SURFACE,
            border=ft.Border.all(1, BORDER_COLOR),
            border_radius=12,
            padding=16,
            content=self.cal_detail_col,
        )

        body_layout = (
            ft.Row(expand=True, spacing=16, controls=[cal_grid_box, cal_detail_box])
            if self.is_desktop()
            else ft.Column(expand=True, spacing=12, scroll=ft.ScrollMode.AUTO, controls=[cal_grid_box, cal_detail_box])
        )

        return ft.Container(
            padding=18 if self.is_desktop() else 10,
            expand=True,
            content=ft.Column(
                expand=True,
                spacing=14,
                controls=[
                    nav_bar,
                    body_layout,
                ],
            ),
        )

    def _legend_dot(self, color: str, label: str) -> ft.Row:
        return ft.Row(
            spacing=6,
            controls=[
                ft.Container(width=10, height=10, border_radius=5, bgcolor=color),
                ft.Text(label, size=11, color=TEXT_SECONDARY),
            ],
        )

    def _shift_month(self, delta: int):
        m = self.cal_month + delta
        y = self.cal_year
        if m < 1:
            m = 12
            y -= 1
        elif m > 12:
            m = 1
            y += 1
        self.cal_year, self.cal_month = y, m
        self.cal_selected_date = date(y, m, 1)
        self._refresh_calendar(update_page=True)

    def _go_today(self, e):
        today = datetime.now().date()
        self.cal_year = today.year
        self.cal_month = today.month
        self.cal_selected_date = today
        self._refresh_calendar(update_page=True)

    def _select_cal_day(self, d: date):
        self.cal_selected_date = d
        self._refresh_calendar(update_page=True)

    def _refresh_calendar(self, update_page: bool = True):
        if self.cal_grid_col is None or self.cal_detail_col is None:
            return

        self.cal_month_label.value = f"{GREEK_MONTHS[self.cal_month]} {self.cal_year}"
        month_data = calculations.generate_month_calendar_data(
            self.cal_year, self.cal_month, patient_id=self.active_patient_id
        )

        today = datetime.now().date()
        first_day = date(self.cal_year, self.cal_month, 1)
        start_weekday = first_day.weekday()  # 0=Mon..6=Sun
        if self.cal_month == 12:
            days_in_month = 31
        else:
            days_in_month = (date(self.cal_year, self.cal_month + 1, 1) - first_day).days

        self.cal_grid_col.controls.clear()

        is_desk = self.is_desktop()
        cell_h = 82 if is_desk else 70
        cell_pad = 6 if is_desk else 4
        col_gap = 6 if is_desk else 4
        self.cal_grid_col.spacing = col_gap

        # Weekday header row
        header_row = ft.Row(
            spacing=col_gap,
            controls=[
                ft.Container(
                    expand=True,
                    alignment=ft.Alignment(0, 0),
                    padding=ft.Padding.symmetric(vertical=4),
                    content=ft.Text(dname, size=11 if not is_desk else 12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT),
                )
                for dname in calculations.WEEKDAY_NAMES_SHORT
            ],
        )
        self.cal_grid_col.controls.append(header_row)

        # Build 6 week rows max
        cells: list[date | None] = [None] * start_weekday + [
            first_day + timedelta(days=i) for i in range(days_in_month)
        ]
        while len(cells) % 7 != 0:
            cells.append(None)

        for w in range(0, len(cells), 7):
            week_slice = cells[w : w + 7]
            row_controls = []
            for day_obj in week_slice:
                if day_obj is None:
                    row_controls.append(ft.Container(expand=True, bgcolor="transparent"))
                    continue

                entries = month_data.get(day_obj, [])
                is_today = day_obj == today
                is_selected = day_obj == self.cal_selected_date
                has_depletion = any(item["runs_out_today"] for item in entries)

                bg = PRIMARY_BG if is_selected else SURFACE_ALT
                border_col = PRIMARY if is_selected else (PRIMARY_LIGHT if is_today else BORDER_COLOR)
                border_w = 2 if (is_selected or is_today) else 1

                badges = []
                for item in entries[:2]:
                    pill_col = RED if item["runs_out_today"] else PRIMARY
                    badges.append(
                        ft.Container(
                            bgcolor=RED_BG if item["runs_out_today"] else PRIMARY_BG,
                            border_radius=4,
                            padding=ft.Padding.symmetric(horizontal=3, vertical=1),
                            content=ft.Text(
                                f"{item['name'][:8 if not is_desk else 11]}",
                                size=8 if not is_desk else 9,
                                color=pill_col,
                                max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                        )
                    )
                if len(entries) > 2:
                    badges.append(
                        ft.Text(f"+{len(entries) - 2}", size=8 if not is_desk else 9, color=TEXT_MUTED)
                    )

                day_num_color = PRIMARY_LIGHT if is_today else TEXT_PRIMARY
                top_bar = ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text(str(day_obj.day), size=11 if not is_desk else 12, weight=ft.FontWeight.BOLD, color=day_num_color),
                        ft.Icon(ft.Icons.WARNING_ROUNDED, size=11, color=RED) if has_depletion else ft.Container(),
                    ],
                )

                cell_card = ft.Container(
                    expand=True,
                    height=cell_h,
                    bgcolor=bg,
                    border=ft.Border.all(border_w, border_col),
                    border_radius=8,
                    padding=cell_pad,
                    on_click=lambda e, d=day_obj: self._select_cal_day(d),
                    content=ft.Column(
                        spacing=2,
                        controls=[top_bar, *badges],
                    ),
                )
                row_controls.append(cell_card)

            self.cal_grid_col.controls.append(ft.Row(spacing=col_gap, expand=True, controls=row_controls))

        # Populate right-hand day detail panel
        sel_date = self.cal_selected_date
        sel_entries = month_data.get(sel_date, [])
        self.cal_detail_col.controls.clear()

        wd_name = calculations.WEEKDAY_NAMES_SHORT[sel_date.weekday()]
        self.cal_detail_col.controls.append(
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Text(
                        f"{wd_name}, {sel_date.strftime('%d/%m/%Y')}",
                        size=16,
                        weight=ft.FontWeight.BOLD,
                        color=PRIMARY_LIGHT,
                    ),
                    ft.Container(
                        bgcolor=PRIMARY_BG,
                        border_radius=6,
                        padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                        content=ft.Text(f"{len(sel_entries)} φάρμακα", size=11, color=PRIMARY_LIGHT),
                    ),
                ],
            )
        )
        self.cal_detail_col.controls.append(ft.Divider(color=BORDER_COLOR))

        if not sel_entries:
            self.cal_detail_col.controls.append(
                ft.Container(
                    padding=20,
                    alignment=ft.Alignment(0, 0),
                    content=ft.Text("Δεν υπάρχουν προγραμματισμένα φάρμακα για αυτή την ημέρα.", size=12, color=TEXT_MUTED),
                )
            )
        else:
            # Group by time slot and sort chronologically by meal relation
            for slot in calculations.TIME_SLOTS_ORDER:
                slot_items = [it for it in sel_entries if slot in it["times"]]
                if not slot_items:
                    continue
                slot_items.sort(
                    key=lambda it: (
                        calculations.MEAL_ORDER.get(it["meal_relation"], 2),
                        it["name"].lower(),
                    )
                )
                self.cal_detail_col.controls.append(
                    ft.Text(f"🕒 {slot}", size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)
                )
                for it in slot_items:
                    qty_txt = calculations.format_qty(it["dose_amount"])
                    meal_txt = f" • {it['meal_relation']}" if it["meal_relation"] != "Οποτεδήποτε" else ""
                    warn_badge = (
                        ft.Container(
                            bgcolor=RED_BG,
                            border=ft.Border.all(1, RED),
                            border_radius=6,
                            padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                            content=ft.Text("Τελευταία δόση!", size=10, color=RED, weight=ft.FontWeight.BOLD),
                        )
                        if it["runs_out_today"]
                        else ft.Container()
                    )
                    self.cal_detail_col.controls.append(
                        ft.Container(
                            bgcolor=SURFACE_ALT,
                            border=ft.Border.all(1, RED if it["runs_out_today"] else BORDER_COLOR),
                            border_radius=8,
                            padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                            content=ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Column(
                                        spacing=2,
                                        expand=True,
                                        controls=[
                                            ft.Row(
                                                spacing=6,
                                                controls=[
                                                    ft.Text(it["name"], size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                                    *(
                                                        [
                                                            ft.Container(
                                                                bgcolor=SURFACE,
                                                                border=ft.Border.all(1, it["patient_color"]),
                                                                border_radius=5,
                                                                padding=ft.Padding.symmetric(horizontal=5, vertical=1),
                                                                content=ft.Text(it["patient_name"], size=9, weight=ft.FontWeight.BOLD, color=it["patient_color"]),
                                                            )
                                                        ]
                                                        if self.active_patient_id is None
                                                        else []
                                                    ),
                                                ],
                                            ),
                                            ft.Text(
                                                f"Δόση: {qty_txt} ({it['type']}){meal_txt}",
                                                size=11,
                                                color=TEXT_SECONDARY,
                                            ),
                                        ],
                                    ),
                                    warn_badge,
                                ],
                            ),
                        )
                    )

        if update_page:
            self.page.update()

    # ------------------------------------------------------------------
    # Tab 2: Depletion Forecast & 30-day list
    # ------------------------------------------------------------------
    def create_schedule_tab(self):
        self.schedule_col = ft.Column(controls=[], scroll=ft.ScrollMode.AUTO, expand=True, spacing=8)

        btn_row = ft.Row(
            spacing=10,
            wrap=True,
            run_spacing=8,
            controls=[
                ft.Button(content="Ανανέωση", icon=ft.Icons.REFRESH_ROUNDED, bgcolor=SURFACE_ALT, color=TEXT_PRIMARY, on_click=self.load_schedule),
                ft.Button(content="Εκτύπωση PDF", icon=ft.Icons.PRINT_ROUNDED, bgcolor=PRIMARY_DARK, color="#ffffff", on_click=self.print_schedule, visible=self.is_desktop()),
            ],
        )

        self.load_schedule(update_page=False)

        return ft.Container(
            padding=18 if self.is_desktop() else 12,
            expand=True,
            content=ft.Column(
                expand=True,
                spacing=12,
                controls=[
                    btn_row,
                    ft.Container(
                        expand=True,
                        bgcolor=SURFACE,
                        border=ft.Border.all(1, BORDER_COLOR),
                        border_radius=12,
                        padding=16,
                        content=self.schedule_col,
                    ),
                ],
            ),
        )

    def load_schedule(self, e=None, update_page: bool = True):
        if self.schedule_col is None:
            return
        self.schedule_col.controls.clear()
        _, depletion_list = calculations.get_depletion_info(patient_id=self.active_patient_id)

        self.schedule_col.controls.append(
            ft.Text("Εκτιμώμενες Ημερομηνίες Εξάντλησης", size=16, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)
        )

        if depletion_list:
            for name, dep_date, days, stock, info in depletion_list:
                color = RED if days <= 3 else (AMBER if days <= 7 else PRIMARY_LIGHT)
                bg = RED_BG if days <= 3 else (AMBER_BG if days <= 7 else PRIMARY_BG)
                freq = calculations.format_frequency_label(info["frequency_type"], info["frequency_value"])
                self.schedule_col.controls.append(
                    ft.Container(
                        bgcolor=SURFACE_ALT,
                        border=ft.Border.all(1, BORDER_COLOR),
                        border_radius=10,
                        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            spacing=10,
                            controls=[
                                ft.Column(
                                    spacing=2,
                                    expand=True,
                                    controls=[
                                        ft.Row(
                                            spacing=6,
                                            controls=[
                                                ft.Text(name, size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                                *(
                                                    [
                                                        ft.Container(
                                                            bgcolor=SURFACE,
                                                            border=ft.Border.all(1, info["patient_color"]),
                                                            border_radius=5,
                                                            padding=ft.Padding.symmetric(horizontal=5, vertical=1),
                                                            content=ft.Text(info["patient_name"], size=9, weight=ft.FontWeight.BOLD, color=info["patient_color"]),
                                                        )
                                                    ]
                                                    if self.active_patient_id is None
                                                    else []
                                                ),
                                            ],
                                        ),
                                        ft.Text(
                                            f"Υπόλοιπο: {calculations.format_qty(stock)} τεμ. • Δόση: {calculations.format_qty(info['dose_amount'])} ({', '.join(info['schedule_times'])}) • {freq}",
                                            size=11,
                                            color=TEXT_SECONDARY,
                                        ),
                                    ],
                                ),
                                ft.Container(
                                    bgcolor=bg,
                                    border=ft.Border.all(1, color),
                                    border_radius=8,
                                    padding=ft.Padding.symmetric(horizontal=8, vertical=5),
                                    content=ft.Text(
                                        f"{dep_date.strftime('%d/%m/%Y')}\n({days:.0f} ημ.)" if not self.is_desktop() else f"{dep_date.strftime('%d/%m/%Y')} ({days:.0f} ημ.)",
                                        size=11 if not self.is_desktop() else 12,
                                        weight=ft.FontWeight.BOLD,
                                        color=color,
                                        text_align=ft.TextAlign.CENTER,
                                    ),
                                ),
                            ],
                        ),
                    )
                )
        else:
            self.schedule_col.controls.append(ft.Text("Δεν υπάρχουν φάρμακα με ενεργή δοσολογία.", size=12, color=TEXT_MUTED))

        self.schedule_col.controls.append(ft.Divider(color=BORDER_COLOR))
        self.schedule_col.controls.append(
            ft.Text("Αναλυτικό Πρόγραμμα Επόμενων 30 Ημερών", size=16, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)
        )

        schedule = calculations.generate_schedule(30, patient_id=self.active_patient_id)
        for d, entries in schedule:
            med_labels = [
                f"{it['name']} ({calculations.format_qty(it['dose_amount'])} - {', '.join(it['times'])})"
                for it in entries
            ]
            self.schedule_col.controls.append(
                ft.Text(f"{d.strftime('%d/%m/%Y')}: {', '.join(med_labels)}", size=12, color=TEXT_SECONDARY)
            )

        if update_page:
            self.page.update()

    # ------------------------------------------------------------------
    # Tab 3: Stock
    # ------------------------------------------------------------------
    def create_stock_tab(self):
        self.stock_table = ft.DataTable(
            heading_row_color=SURFACE_ALT,
            columns=[
                ft.DataColumn(ft.Text("ID", size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
                ft.DataColumn(ft.Text("Όνομα", size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
                ft.DataColumn(ft.Text("Κουτιά", size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
                ft.DataColumn(ft.Text("Τεμάχια", size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
                ft.DataColumn(ft.Text("Αρχικό", size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
                ft.DataColumn(ft.Text("Τρέχον Υπόλοιπο", size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
                ft.DataColumn(ft.Text("Ημ. Ελέγχου", size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
            ],
            rows=[],
        )

        btn_row = ft.Row(
            spacing=10,
            wrap=True,
            run_spacing=8,
            controls=[
                ft.Button(content="Ενημέρωση Αποθέματος", icon=ft.Icons.INVENTORY_ROUNDED, bgcolor=PRIMARY_DARK, color="#ffffff", on_click=self.update_stock_dialog),
                ft.Button(content="Ανανέωση", icon=ft.Icons.REFRESH_ROUNDED, bgcolor=SURFACE_ALT, color=TEXT_PRIMARY, on_click=self.load_stock),
                ft.Button(content="Εκτύπωση PDF", icon=ft.Icons.PRINT_ROUNDED, bgcolor=SURFACE_ALT, color=TEXT_PRIMARY, on_click=self.print_stock, visible=self.is_desktop()),
            ],
        )

        self.load_stock(update_page=False)

        return ft.Container(
            padding=18 if self.is_desktop() else 12,
            expand=True,
            content=ft.Column(
                expand=True,
                spacing=12,
                controls=[
                    btn_row,
                    ft.Container(
                        expand=True,
                        bgcolor=SURFACE,
                        border=ft.Border.all(1, BORDER_COLOR),
                        border_radius=12,
                        padding=8,
                        content=ft.Column(
                            controls=[
                                ft.Row(
                                    controls=[self.stock_table],
                                    scroll=ft.ScrollMode.AUTO,
                                )
                            ],
                            scroll=ft.ScrollMode.AUTO,
                            expand=True,
                        ),
                    ),
                ],
            ),
        )

    def load_stock(self, e=None, update_page: bool = True):
        if self.stock_table is None:
            return
        self.stock_table.rows.clear()
        today = datetime.now().date()

        for med in database.get_all_medications(patient_id=self.active_patient_id):
            info = calculations._parse_med_record(med)
            live_balance = calculations.compute_current_stock(info, today)
            med_label = f"{info['name']} [{info['patient_name']}]" if self.active_patient_id is None else info["name"]
            if not info.get("is_active", True):
                med_label += " (Ανενεργό)"
            row = ft.DataRow(
                cells=[
                    ft.DataCell(ft.Text(str(info["id"]), size=12, color=TEXT_MUTED)),
                    ft.DataCell(ft.Text(med_label, size=12, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)),
                    ft.DataCell(ft.Text(str(info["boxes"]), size=12)),
                    ft.DataCell(ft.Text(calculations.format_qty(info["pieces"]), size=12)),
                    ft.DataCell(ft.Text(calculations.format_qty(info["initial_total"]), size=12)),
                    ft.DataCell(ft.Text(calculations.format_qty(live_balance), size=12, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT)),
                    ft.DataCell(ft.Text(info["inv_date_str"], size=12, color=TEXT_SECONDARY)),
                ],
                data=(info["id"], info["name"], info["boxes"], info["pieces"], info["inv_date_str"]),
                on_select_change=self._on_stock_row_select,
            )
            self.stock_table.rows.append(row)

        if update_page:
            self.page.update()

    def _on_stock_row_select(self, e):
        for r in self.stock_table.rows:
            r.selected = r is e.control
        self.page.update()

    def update_stock_dialog(self, e):
        selected_row = next((r for r in self.stock_table.rows if r.selected), None)
        if not selected_row:
            self.show_warning("Επιλέξτε πρώτα μια γραμμή από τον πίνακα αποθέματος.")
            return

        med_id, name, current_boxes, current_pieces, current_inv_date = selected_row.data
        boxes_field = ft.TextField(label="Κουτιά", value=str(current_boxes), keyboard_type=ft.KeyboardType.NUMBER, border=ft.OutlineInputBorder(border_radius=8))
        pieces_field = ft.TextField(label="Τεμάχια", value=f"{current_pieces:g}", keyboard_type=ft.KeyboardType.NUMBER, border=ft.OutlineInputBorder(border_radius=8))
        default_inv = current_inv_date if (current_inv_date and current_inv_date != "-") else datetime.now().strftime("%Y-%m-%d")
        inv_date_field = ft.TextField(
            label="Ημερομηνία Ελέγχου (YYYY-MM-DD)",
            value=default_inv,
            hint_text="YYYY-MM-DD",
            width=240,
            border=ft.OutlineInputBorder(border_radius=8),
        )

        def set_today(ev):
            inv_date_field.value = datetime.now().strftime("%Y-%m-%d")
            self.page.update()

        def save_stock(ev):
            try:
                boxes = int(boxes_field.value or 0)
                pieces = _parse_float(pieces_field.value, 0.0)
            except ValueError:
                self.show_error("Παρακαλώ εισάγετε έγκυρους αριθμούς.")
                return
            inv_val = (inv_date_field.value or "").strip()
            try:
                datetime.strptime(inv_val, "%Y-%m-%d")
            except ValueError:
                self.show_error("Μη έγκυρη ημερομηνία ελέγχου (χρησιμοποιήστε YYYY-MM-DD).")
                return
            database.update_stock(med_id, boxes, pieces, inventory_date=inv_val)
            self.page.pop_dialog()
            self.load_stock()
            self.show_success(f"Ενημερώθηκε το απόθεμα για «{name}» ({inv_val}).")

        dialog = ft.AlertDialog(
            title=ft.Text(f"Ενημέρωση Αποθέματος - {name}"),
            bgcolor=SURFACE,
            content=ft.Column(
                controls=[
                    boxes_field,
                    pieces_field,
                    ft.Row(
                        spacing=8,
                        controls=[
                            inv_date_field,
                            ft.TextButton(content="Σήμερα", on_click=set_today),
                        ],
                    ),
                ],
                tight=True,
                spacing=10,
            ),
            actions=[
                ft.TextButton(content="Αποθήκευση", on_click=save_stock),
                ft.TextButton(content="Ακύρωση", on_click=lambda ev: self.close_dialog()),
            ],
        )
        self.page.show_dialog(dialog)

    # ------------------------------------------------------------------
    # Tab 4: I/O (JSON Backup & Restore with FilePicker)
    # ------------------------------------------------------------------
    def create_io_tab(self):
        is_desk = self.is_desktop()
        meds_count = len(database.get_all_medications())

        export_card = ft.Container(
            col={"xs": 12, "md": 6},
            bgcolor=SURFACE,
            border=ft.Border.all(1, BORDER_COLOR),
            border_radius=12,
            padding=18,
            content=ft.Column(
                spacing=10,
                controls=[
                    ft.Row(
                        spacing=10,
                        controls=[
                            ft.Container(
                                width=38,
                                height=38,
                                border_radius=10,
                                bgcolor=PRIMARY_BG,
                                alignment=ft.Alignment(0, 0),
                                content=ft.Icon(ft.Icons.UPLOAD_FILE_ROUNDED, color=PRIMARY_LIGHT, size=20),
                            ),
                            ft.Column(
                                spacing=2,
                                expand=True,
                                controls=[
                                    ft.Text("Εξαγωγή Αντιγράφου", size=15, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ft.Text(f"{meds_count} καταχωρημένα φάρμακα", size=11, color=PRIMARY_LIGHT),
                                ],
                            ),
                        ],
                    ),
                    ft.Text(
                        "Αποθηκεύστε όλα τα φάρμακα, τις δοσολογίες και τα αποθέματα σε αρχείο JSON.",
                        size=12,
                        color=TEXT_SECONDARY,
                    ),
                    ft.Button(
                        content="Εξαγωγή σε Αρχείο (JSON)",
                        icon=ft.Icons.SAVE_ALT_ROUNDED,
                        bgcolor=PRIMARY_DARK,
                        color="#ffffff",
                        expand=True,
                        on_click=self.export_data_click,
                    ),
                ],
            ),
        )

        import_card = ft.Container(
            col={"xs": 12, "md": 6},
            bgcolor=SURFACE,
            border=ft.Border.all(1, BORDER_COLOR),
            border_radius=12,
            padding=18,
            content=ft.Column(
                spacing=10,
                controls=[
                    ft.Row(
                        spacing=10,
                        controls=[
                            ft.Container(
                                width=38,
                                height=38,
                                border_radius=10,
                                bgcolor=SURFACE_ALT,
                                alignment=ft.Alignment(0, 0),
                                content=ft.Icon(ft.Icons.DOWNLOAD_ROUNDED, color=PRIMARY_LIGHT, size=20),
                            ),
                            ft.Column(
                                spacing=2,
                                expand=True,
                                controls=[
                                    ft.Text("Εισαγωγή Αντιγράφου", size=15, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ft.Text("Επαναφορά από αρχείο JSON", size=11, color=TEXT_SECONDARY),
                                ],
                            ),
                        ],
                    ),
                    ft.Text(
                        "Επιλέξτε αρχείο backup για να επαναφέρετε τη λίστα φαρμάκων και το απόθεμα.",
                        size=12,
                        color=TEXT_SECONDARY,
                    ),
                    ft.Button(
                        content="Εισαγωγή από Αρχείο (JSON)",
                        icon=ft.Icons.FOLDER_OPEN_ROUNDED,
                        bgcolor=SURFACE_ALT,
                        color=TEXT_PRIMARY,
                        expand=True,
                        on_click=self.import_data_click,
                    ),
                ],
            ),
        )

        qr_sync_card = ft.Container(
            bgcolor=SURFACE,
            border=ft.Border.all(1, PRIMARY_DARK),
            border_radius=12,
            padding=18,
            content=ft.Column(
                spacing=12,
                controls=[
                    ft.Row(
                        spacing=10,
                        controls=[
                            ft.Container(
                                width=38,
                                height=38,
                                border_radius=10,
                                bgcolor=PRIMARY_BG,
                                alignment=ft.Alignment(0, 0),
                                content=ft.Icon(ft.Icons.QR_CODE_2_ROUNDED, color=PRIMARY_LIGHT, size=22),
                            ),
                            ft.Column(
                                spacing=2,
                                expand=True,
                                controls=[
                                    ft.Text("Συγχρονισμός με QR Code", size=15, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ft.Text("Απευθείας μεταφορά φαρμάκων στο ίδιο Wi-Fi", size=11, color=PRIMARY_LIGHT),
                                ],
                            ),
                        ],
                    ),
                    ft.Text(
                        "Στείλτε όλα τα φάρμακά σας από τη μία συσκευή στην άλλη σκανάροντας ένα QR Code.",
                        size=12,
                        color=TEXT_SECONDARY,
                    ),
                    ft.Row(
                        spacing=10,
                        wrap=True,
                        run_spacing=8,
                        controls=[
                            ft.Button(
                                content="Αποστολή (Εμφάνιση QR)",
                                icon=ft.Icons.QR_CODE_ROUNDED,
                                bgcolor=PRIMARY_DARK,
                                color="#ffffff",
                                on_click=self.start_qr_send_dialog,
                            ),
                            ft.Button(
                                content="Λήψη (Σάρωση QR)",
                                icon=ft.Icons.QR_CODE_SCANNER_ROUNDED,
                                bgcolor=SURFACE_ALT,
                                color=TEXT_PRIMARY,
                                on_click=self.start_qr_receive_dialog,
                            ),
                        ],
                    ),
                ],
            ),
        )

        return ft.Container(
            padding=32 if is_desk else 14,
            expand=True,
            content=ft.Column(
                scroll=ft.ScrollMode.AUTO,
                spacing=16,
                controls=[
                    ft.Row(
                        spacing=12,
                        controls=[
                            ft.Icon(ft.Icons.BACKUP_ROUNDED, size=32, color=PRIMARY_LIGHT),
                            ft.Column(
                                spacing=2,
                                expand=True,
                                controls=[
                                    ft.Text("Διαχείριση Αντιγράφων & Συγχρονισμός", size=18 if is_desk else 16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ft.Text(
                                        "Συγχρονίστε με QR Code ή δημιουργήστε αντίγραφα ασφαλείας JSON.",
                                        size=12,
                                        color=TEXT_SECONDARY,
                                    ),
                                ],
                            ),
                        ],
                    ),
                    qr_sync_card,
                    ft.ResponsiveRow(
                        spacing=14,
                        run_spacing=14,
                        controls=[export_card, import_card],
                    ),
                ],
            ),
        )

    def start_qr_send_dialog(self, e):
        sync_pid = None
        scope_lbl = "Πλήρης συγχρονισμός (Όλοι οι ασθενείς & Κοινό Απόθεμα)"
        meds_count = len(database.get_all_medications(patient_id=None))
        status_lbl = ft.Text(
            f"Έτοιμα {meds_count} φάρμακα ({scope_lbl}) για αμφίπλευρο συγχρονισμό.",
            size=12,
            weight=ft.FontWeight.BOLD,
            color=PRIMARY_LIGHT,
            text_align=ft.TextAlign.CENTER,
        )

        def on_peer_sync(added: int, updated: int, kept: int):
            async def _refresh():
                status_lbl.value = f"Συγχρονίστηκε αμφίπλευρα! (+{added} νέα, ~{updated} ενημερώθηκαν)"
                self._render_current_tab()
                self.page.update()

            self.page.run_task(_refresh)

        try:
            server, url, qr_png = sync_service.start_sync_server(on_peer_sync=on_peer_sync, patient_id=sync_pid)
        except Exception as ex:
            self.show_error(f"Αδυναμία εκκίνησης συγχρονισμού: {ex}")
            return

        def close_qr(ev):
            try:
                server.shutdown()
                server.server_close()
            except Exception:
                pass
            self.page.pop_dialog()

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Αμφίπλευρος Συγχρονισμός QR", weight=ft.FontWeight.BOLD),
            bgcolor=SURFACE,
            content=ft.Column(
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=10,
                controls=[
                    ft.Container(
                        bgcolor="#ffffff",
                        border_radius=12,
                        padding=10,
                        content=ft.Image(src=qr_png, width=210, height=210, gapless_playback=True),
                    ),
                    status_lbl,
                    ft.Text(
                        "Ανοίξτε το Pharmopheleia στην άλλη συσκευή (στο ίδιο Wi-Fi) → I/O → «Λήψη (Σάρωση QR)».",
                        size=11,
                        color=TEXT_SECONDARY,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.Text(url, size=10, color=TEXT_MUTED, selectable=True, text_align=ft.TextAlign.CENTER),
                ],
            ),
            actions=[
                ft.TextButton(content="Κλείσιμο", on_click=close_qr),
            ],
        )
        self.page.show_dialog(dialog)

    async def start_qr_receive_dialog(self, e):
        if self.is_android():
            try:
                srv, port = sync_service.create_scan_bridge_socket()
                await self.url_launcher.launch_url(f"pharmopheleia://scan?port={port}")
                scanned = await asyncio.to_thread(sync_service.wait_for_scan_result, srv)
                if scanned:
                    await self._process_qr_sync_input(scanned)
                    return
            except Exception as ex:
                self.show_warning(f"Η κάμερα δεν ανταποκρίθηκε ({ex}). Χρησιμοποιήστε σύνδεσμο.")

        url_field = ft.TextField(
            label="Σύνδεσμος συγχρονισμού (http://...)",
            hint_text="π.χ. http://192.168.0.15:54321/sync?t=...",
            border=ft.OutlineInputBorder(border_radius=8),
            autofocus=True,
        )

        async def do_fetch(ev):
            val = (url_field.value or "").strip()
            if not val:
                self.show_warning("Εισάγετε το σύνδεσμο συγχρονισμού.")
                return
            self.page.pop_dialog()
            await self._process_qr_sync_input(val)

        dialog = ft.AlertDialog(
            title=ft.Text("Λήψη Δεδομένων Συγχρονισμού", weight=ft.FontWeight.BOLD),
            bgcolor=SURFACE,
            content=ft.Column(
                tight=True,
                spacing=10,
                controls=[
                    ft.Text(
                        "Επικολλήστε τον σύνδεσμο από την οθόνη αποστολής της άλλης συσκευής:",
                        size=12,
                        color=TEXT_SECONDARY,
                    ),
                    url_field,
                ],
            ),
            actions=[
                ft.TextButton(content="Λήψη", on_click=do_fetch),
                ft.TextButton(content="Ακύρωση", on_click=lambda ev: self.close_dialog()),
            ],
        )
        self.page.show_dialog(dialog)

    async def _process_qr_sync_input(self, raw_input: str):
        try:
            payload, inv_date = await asyncio.to_thread(sync_service.fetch_sync_payload, raw_input)
        except Exception as ex:
            self.show_error(f"Αποτυχία σύνδεσης/ανάγνωσης: {ex}")
            return

        meds_count = len(payload.get("medications", [])) if isinstance(payload, dict) else len(payload)
        is_http = (raw_input or "").strip().startswith("http")

        async def do_two_way_merge(ev):
            try:
                added, updated, kept = database.merge_data_v2(payload, inv_date)
                peer_msg = ""
                if is_http:
                    try:
                        res = await asyncio.to_thread(
                            sync_service.push_sync_payload, raw_input.strip(), None
                        )
                        if res.get("ok"):
                            peer_msg = f" | Αποστολή πίσω: +{res.get('added', 0)} νέα, ~{res.get('updated', 0)} ενημ."
                    except Exception:
                        pass
                self.page.pop_dialog()
                self.refresh_patient_switcher()
                self._render_current_tab()
                self.show_success(f"Αμφίπλευρος συγχρονισμός: +{added} νέα, ~{updated} ενημ.{peer_msg}")
            except Exception as ex:
                self.show_error(f"Σφάλμα συγχρονισμού: {ex}")

        def do_overwrite(ev):
            try:
                database.import_data(payload, inv_date)
                self.page.pop_dialog()
                self.refresh_patient_switcher()
                self._render_current_tab()
                self.show_success(f"Αντικαταστάθηκαν με {meds_count} φάρμακα.")
            except Exception as ex:
                self.show_error(f"Σφάλμα εισαγωγής: {ex}")

        confirm_dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Αμφίπλευρος Συγχρονισμός", weight=ft.FontWeight.BOLD),
            bgcolor=SURFACE,
            content=ft.Text(
                f"Βρέθηκαν {meds_count} φάρμακα στην άλλη συσκευή.\n\n"
                "• «Συγχώνευση (Αμφίπλευρα)»: Ενώνει ασθενείς, παθήσεις, αλλεργίες & φάρμακα κρατώντας τα πιο πρόσφατα.\n"
                "• «Αντικατάσταση όλων»: Διαγράφει τα τοπικά και κρατά μόνο της άλλης συσκευής."
            ),
            actions=[
                ft.TextButton(content="Συγχώνευση (Αμφίπλευρα)", on_click=do_two_way_merge),
                ft.TextButton(content="Αντικατάσταση όλων", style=ft.ButtonStyle(color=AMBER), on_click=do_overwrite),
                ft.TextButton(content="Ακύρωση", on_click=lambda ev: self.close_dialog()),
            ],
        )
        self.page.show_dialog(confirm_dialog)

    async def export_data_click(self, e):
        try:
            data = database.export_data_v2(patient_id=self.active_patient_id)
            json_bytes = json.dumps(data, ensure_ascii=False, indent=4).encode("utf-8")
            path = await self.file_picker.save_file(
                dialog_title="Εξαγωγή Δεδομένων Pharmopheleia",
                file_name=f"pharmopheleia_backup_{datetime.now().strftime('%Y%m%d')}.json",
                allowed_extensions=["json"],
                src_bytes=json_bytes,
            )
            if not path:
                return
            if not self.is_android() and not path.startswith("content://"):
                with open(path, "wb") as f:
                    f.write(json_bytes)
            self.show_success("Τα δεδομένα εξήχθησαν με επιτυχία.")
        except Exception as ex:
            self.show_error(f"Αποτυχία εξαγωγής: {ex}")

    async def import_data_click(self, e):
        files = await self.file_picker.pick_files(
            dialog_title="Επιλογή αρχείου αντιγράφου (JSON)",
            allowed_extensions=["json"],
            allow_multiple=False,
        )
        if not files:
            return
        filename = files[0].path
        if not filename:
            return

        default_date = datetime.now().strftime("%Y-%m-%d")
        inv_date_field = ft.TextField(
            label="Ημερομηνία Ελέγχου (YYYY-MM-DD)",
            value=default_date,
            border=ft.OutlineInputBorder(border_radius=8),
        )

        def proceed_import(ev):
            inv_date = (inv_date_field.value or "").strip()
            try:
                datetime.strptime(inv_date, "%Y-%m-%d")
            except ValueError:
                self.show_error("Μη έγκυρη μορφή ημερομηνίας. Χρησιμοποιήστε YYYY-MM-DD.")
                return
            self.page.pop_dialog()
            self.confirm_import(filename, inv_date)

        date_dialog = ft.AlertDialog(
            title=ft.Text("Ημερομηνία Ελέγχου"),
            bgcolor=SURFACE,
            content=inv_date_field,
            actions=[
                ft.TextButton(content="Συνέχεια", on_click=proceed_import),
                ft.TextButton(content="Ακύρωση", on_click=lambda ev: self.close_dialog()),
            ],
        )
        self.page.show_dialog(date_dialog)

    def confirm_import(self, filename: str, inv_date: str):
        def do_import(ev):
            try:
                with open(filename, "r", encoding="utf-8") as f:
                    data = json.load(f)
                database.import_data(data, inv_date)
                self.page.pop_dialog()
                self._render_current_tab()
                self.show_success("Τα δεδομένα εισήχθησαν με επιτυχία.")
            except Exception as ex:
                self.show_error(f"Αποτυχία εισαγωγής: {ex}")

        confirm_dialog = ft.AlertDialog(
            title=ft.Text("Προσοχή"),
            bgcolor=SURFACE,
            content=ft.Text("Η εισαγωγή θα αντικαταστήσει ΟΛΑ τα τρέχοντα δεδομένα. Συνέχεια;"),
            actions=[
                ft.TextButton(content="Ναι, Εισαγωγή", style=ft.ButtonStyle(color=AMBER), on_click=do_import),
                ft.TextButton(content="Όχι", on_click=lambda ev: self.close_dialog()),
            ],
        )
        self.page.show_dialog(confirm_dialog)

    # ------------------------------------------------------------------
    # Tab 5: Help
    # ------------------------------------------------------------------
    def create_help_tab(self):
        async def open_author(e):
            await self.url_launcher.launch_url("https://github.com/spyalekos")

        return ft.Container(
            padding=28 if self.is_desktop() else 14,
            expand=True,
            content=ft.Column(
                spacing=12,
                scroll=ft.ScrollMode.AUTO,
                controls=[
                    ft.Text("Οδηγός Βοήθειας & Πληροφορίες", size=20 if self.is_desktop() else 18, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT),
                    ft.Divider(color=BORDER_COLOR),
                    ft.Text("Καλώς ορίσατε στο Pharmopheleia!", size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Text(
                        "Το Pharmopheleia είναι ο ολοκληρωμένος οικογενειακός διαχειριστής φαρμακευτικής αγωγής, δοσολογίας, παθήσεων, αλλεργιών, αλληλεπιδράσεων και αποθέματος.",
                        size=13,
                        color=TEXT_SECONDARY,
                    ),
                    ft.Text("1. Πολλαπλοί Ασθενείς & Κοινό Απόθεμα", size=14, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT),
                    ft.Text(
                        "• Από το κουμπί επιλογής ασθενή στην κορυφή, διαχειριστείτε ξεχωριστά προφίλ μελών οικογένειας, την προβολή «Όλοι οι Ασθενείς» ή το «Κοινό Απόθεμα» (φάρμακα χωρίς συγκεκριμένο ασθενή).\n"
                        "• Στην καρτέλα «Καρτέλα» βλέπετε τη συγκεντρωτική ιατρική εικόνα κάθε ασθενή, τις αλλεργίες, τις παθήσεις, την αγωγή, τον δείκτη ασφάλειας και μπορείτε να εξάγετε καθαρή ιατρική καρτέλα σε PDF.",
                        size=13,
                        color=TEXT_SECONDARY,
                    ),
                    ft.Text("2. Φάρμακα, Δοσολογία & Κατάσταση Παύσης", size=14, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT),
                    ft.Text(
                        "• Πατήστε «Νέο Φάρμακο» ή κάντε κλικ σε οποιαδήποτε γραμμή για επεξεργασία.\n"
                        "• Χρησιμοποιήστε τη ζωντανή αναζήτηση από τη βάση ή το κουμπί «Αναζήτηση Δραστικών» (online) για αυτόματη συμπλήρωση δραστικών ουσιών και κατηγορίας.\n"
                        "• Ορίστε ποσότητα (½, 1, 1½, 2 ή δεκαδικά), ώρες λήψης, σχέση με φαγητό και συχνότητα.\n"
                        "• Απενεργοποιήστε τον διακόπτη «Ενεργή αγωγή» όταν ένα φάρμακο βρίσκεται προσωρινά σε παύση: διατηρείται η δοσολογία και η πάθησή του χωρίς να εμφανίζεται στο ημερολόγιο ή στους ελέγχους.",
                        size=13,
                        color=TEXT_SECONDARY,
                    ),
                    ft.Text("3. Παθήσεις, Αλλεργίες & Έλεγχος Αλληλεπιδράσεων", size=14, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT),
                    ft.Text(
                        "• Δηλώστε χρόνιες ή πεπερασμένες παθήσεις (με ημερομηνία έναρξης & διάρκεια ημερών) — τα φάρμακα πεπερασμένων θεραπειών σταματούν αυτόματα στο ημερολόγιο μετά τη λήξη.\n"
                        "• Καταχωρίστε αλλεργίες (σε δραστική ουσία, φαρμακευτική ομάδα, σκεύασμα ή τρόφιμο όπως γκρέιπφρουτ) με ζωντανή αναζήτηση.\n"
                        "• Το Pharmopheleia ελέγχει αυτόματα offline για διπλές δραστικές, αλληλεπιδράσεις φαρμάκων (βάση DDInter 2.0) και περιορισμούς με τροφές/ποτά (π.χ. στατίνες & γκρέιπφρουτ).\n"
                        "• Μέσα από την Καρτέλα Ασθενή μπορείτε να αντλήσετε επίσημες οδηγίες από το openFDA ή να ανοίξετε το Drugs.com με αυτόματη αντιγραφή των δραστικών.",
                        size=13,
                        color=TEXT_SECONDARY,
                    ),
                    ft.Text("4. Ημερολόγιο, Απόθεμα & Συγχρονισμός QR / JSON", size=14, weight=ft.FontWeight.BOLD, color=PRIMARY_LIGHT),
                    ft.Text(
                        "• Στο «Ημερολόγιο» και την «Εξάντληση» βλέπετε το αναλυτικό πρόγραμμα και τις ημέρες εξάντλησης.\n"
                        "• Στο «Απόθεμα» μπορείτε να ενημερώνετε κουτιά, τεμάχια και την ημερομηνία ελέγχου (ή γρήγορα «+1 Κουτί»).\n"
                        "• Στην καρτέλα «I/O» πραγματοποιείται αμφίπλευρος συγχρονισμός μέσω QR Code (στο ίδιο Wi-Fi) και εξαγωγή/εισαγωγή αντιγράφων JSON.",
                        size=13,
                        color=TEXT_SECONDARY,
                    ),
                    ft.Text(
                        "Ιατρική Αποποίηση: Οι έλεγχοι αλλεργιών και αλληλεπιδράσεων έχουν αποκλειστικά ενημερωτικό χαρακτήρα και δεν υποκαθιστούν τη γνωμάτευση γιατρού ή φαρμακοποιού.",
                        size=11,
                        italic=True,
                        color=TEXT_MUTED,
                    ),
                    ft.Divider(color=BORDER_COLOR),
                    ft.Row(
                        spacing=12,
                        wrap=True,
                        run_spacing=8,
                        controls=[
                            ft.Text(f"Έκδοση v{__version__} • Copyright (C) 2026 SpyAlekos", size=12, color=TEXT_MUTED),
                            ft.OutlinedButton(
                                content="Δημιουργός: SpyAlekos",
                                icon=ft.Icons.OPEN_IN_NEW_ROUNDED,
                                on_click=open_author,
                            ),
                        ],
                    ),
                ],
            ),
        )

    # ------------------------------------------------------------------
    # PDF Printing (Cross-platform)
    # ------------------------------------------------------------------
    def is_android(self) -> bool:
        if getattr(self.page, "platform", None) == ft.PagePlatform.ANDROID:
            return True
        return database.is_android()

    def is_desktop(self):
        if self.is_android():
            return False
        return platform.system() in ["Windows", "Darwin", "Linux"]

    def print_schedule(self, e):
        self.print_content("Πρόγραμμα Ανάλωσης Φαρμάκων", self.schedule_col.controls if self.schedule_col else [])

    def print_stock(self, e):
        try:
            pdf = PDF(orientation="L", format="A4")
            pdf.alias_nb_pages()
            pdf.set_margins(15, 15, 15)
            pdf.set_auto_page_break(auto=True, margin=20)
            pdf.add_page()

            pdf.set_font(pdf.font_family_name, "B", 14)
            pdf.cell(0, 10, "Κατάσταση Αποθήκης Φαρμάκων", align="C")
            pdf.ln()
            pdf.set_font(pdf.font_family_name, "", 8)
            pdf.cell(0, 6, datetime.now().strftime("%d/%m/%Y %H:%M"), align="C")
            pdf.ln(10)

            col_widths = [100, 30, 30, 30, 40, 40]
            headers = ["Όνομα", "Κουτιά", "Τεμάχια", "Αρχικό", "Υπόλοιπο", "Έλεγχος"]
            pdf.set_font(pdf.font_family_name, "B", 10)
            pdf.set_fill_color(210, 235, 224)
            for i, header in enumerate(headers):
                pdf.cell(col_widths[i], 8, header, border=1, align="C", fill=True)
            pdf.ln()

            pdf.set_font(pdf.font_family_name, "", 9)
            for row in self.stock_table.rows:
                vals = [str(getattr(row.cells[idx].content, "value", "")) for idx in range(1, 7)]
                vals[0] = vals[0][:35]
                aligns = ["L", "C", "C", "C", "C", "C"]
                for i, val in enumerate(vals):
                    pdf.cell(col_widths[i], 7, val, border=1, align=aligns[i])
                pdf.ln()

            pdf_path = os.path.join(tempfile.gettempdir(), f"pharmasave_stock_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf")
            pdf.output(pdf_path)
            _open_file_cross_platform(pdf_path)
            self.show_success("Το PDF άνοιξε για εκτύπωση.")
        except Exception as ex:
            self.show_error(f"Σφάλμα PDF: {str(ex)[:80]}")

    def print_content(self, title: str, content_controls):
        try:
            pdf = PDF(orientation="L", format="A4")
            pdf.alias_nb_pages()
            left_margin = 15
            pdf.set_margins(left_margin, 15, 15)
            pdf.set_auto_page_break(auto=True, margin=15)
            pdf.add_page()
            effective_width = 297 - 30

            pdf.set_font(pdf.font_family_name, "B", 14)
            pdf.cell(effective_width, 10, title, align="C")
            pdf.ln()
            pdf.set_font(pdf.font_family_name, "", 8)
            pdf.cell(effective_width, 6, datetime.now().strftime("%d/%m/%Y %H:%M"), align="C")
            pdf.ln(10)

            pdf.set_font(pdf.font_family_name, "", 9)
            for line in self._extract_text_lines(content_controls):
                if line and line.strip():
                    pdf.set_x(left_margin)
                    pdf.multi_cell(effective_width, 5, line[:180])

            pdf_path = os.path.join(tempfile.gettempdir(), f"pharmasave_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf")
            pdf.output(pdf_path)
            _open_file_cross_platform(pdf_path)
            self.show_success("Το PDF άνοιξε για εκτύπωση.")
        except Exception as ex:
            self.show_error(f"Σφάλμα PDF: {str(ex)[:80]}")

    def _extract_text_lines(self, controls) -> list[str]:
        lines = []
        for control in controls:
            if isinstance(control, ft.Text) and control.value:
                lines.append(str(control.value))
            elif isinstance(control, (ft.Column, ft.Row)):
                lines.extend(self._extract_text_lines(control.controls))
            elif isinstance(control, ft.Container) and control.content is not None:
                lines.extend(self._extract_text_lines([control.content]))
        return lines

    # ------------------------------------------------------------------
    # Dialog & SnackBar Helpers
    # ------------------------------------------------------------------
    def close_dialog(self):
        self.page.pop_dialog()

    def show_error(self, message: str):
        self.show_snackbar(message, RED)

    def show_warning(self, message: str):
        self.show_snackbar(message, AMBER)

    def show_success(self, message: str):
        self.show_snackbar(message, PRIMARY_DARK)

    def show_snackbar(self, message: str, color: str):
        snackbar = ft.SnackBar(
            content=ft.Text(message, color="#ffffff", weight=ft.FontWeight.W_500),
            bgcolor=color,
        )
        self.page.show_dialog(snackbar)


def main(page: ft.Page):
    os.environ.pop("FLET_HIDE_WINDOW_ON_START", None)
    MedicationApp(page)
    if sys.platform == "win32":
        try:
            import pyi_splash
            pyi_splash.close()
        except Exception:
            pass


if __name__ == "__main__":
    ft.run(main)
