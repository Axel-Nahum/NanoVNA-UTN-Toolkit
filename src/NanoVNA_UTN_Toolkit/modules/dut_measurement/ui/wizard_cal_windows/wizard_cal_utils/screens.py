from NanoVNA_UTN_Toolkit.utils import safe_import
import logging
import sys

from pathlib import Path

from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QMessageBox, QGroupBox, QFormLayout, QDoubleSpinBox, QSpinBox,
    QWidget, QPushButton, QFrame, QStyledItemDelegate
)
from PySide6.QtGui import QColor
from PySide6.QtCore import Qt
from shiboken6 import isValid

# Import SmartDatapointsSpinBox for intelligent datapoints navigation
from NanoVNA_UTN_Toolkit.modules.dut_measurement.ui.sweep_window.sweep_options_window import SmartDatapointsSpinBox
from NanoVNA_UTN_Toolkit.shared.utils.dark_light_mode.spinbox_style import apply_borderless_spinbox_style

get_settings = safe_import("NanoVNA_UTN_Toolkit.shared.utils.resources.settings_utils", "get_settings")

try:
    from NanoVNA_UTN_Toolkit.modules.dut_measurement.ui.wizard_cal_windows.wizard_cal_utils.screens_utils import(clear_main_content, get_steps_for_method, show_current_step_measurement, 
                                                                                        clear_content)
except ImportError as e:
    logging.error("Failed to import required modules: %s", e)
    logging.info("Please make sure you're running from the correct directory and install all dependencies with: pip install -r requirements.txt")
    sys.exit(1)

try:
    from NanoVNA_UTN_Toolkit.modules.dut_measurement.ui.wizard_cal_windows.wizard_cal_utils.sweep_cal import(get_sweep_start_frequency, get_sweep_stop_frequency, get_sweep_steps,
                                                                                      update_spinbox_range, update_device_limits,
                                                                                      update_sweep_config, perform_calibration_measurement
                                                                                    )
    from NanoVNA_UTN_Toolkit.modules.dut_measurement.ui.wizard_cal_windows.wizard_cal_utils.frequency_cal import get_frequency_limits
except ImportError as e:
    logging.error("Failed to import required modules: %s", e)
    logging.info("Please make sure you're running from the correct directory and install all dependencies with: pip install -r requirements.txt")
    sys.exit(1)

update_frequency_ranges, on_frequency_changed_range, get_frequency_limits = safe_import("NanoVNA_UTN_Toolkit.modules.dut_measurement.ui.wizard_cal_windows.wizard_cal_utils.frequency_cal", "update_frequency_ranges", "on_frequency_changed_range", "get_frequency_limits")

finish_wizard = safe_import("NanoVNA_UTN_Toolkit.modules.dut_measurement.ui.wizard_cal_windows.wizard_cal_utils.finish_cal", "finish_wizard")

# ------------------------------------------------------------------------------------------------------------------ #

class CenterDelegate(QStyledItemDelegate):
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.displayAlignment = Qt.AlignCenter

def return_to_welcome(self):
    """Return to the welcome window"""
    try:
        logging.info("Returning to welcome window from calibration wizard")
        
        # Import welcome window
        from NanoVNA_UTN_Toolkit.modules.dut_measurement.ui.welcome_window.welcome_windows import NanoVNAWelcome
        
        # Create welcome window with VNA device if available
        self.welcome_window = NanoVNAWelcome(vna_device=self.vna_device) if self.vna_device else NanoVNAWelcome()
        
        # Show welcome window
        self.welcome_window.show()
        logging.info("Welcome window opened successfully")
        
        # Close wizard
        self.close()
        
    except Exception as e:
        logging.error(f"Error returning to welcome window: {e}")
        QMessageBox.critical(
            self, 
            "Error", 
            f"Failed to return to welcome window: {str(e)}"
        )

def return_to_graphics(self):
    """Return to the graphics window"""
    try:
        logging.info("Returning to graphics window from calibration wizard")
        
        # Import graphic window
        from NanoVNA_UTN_Toolkit.modules.dut_measurement.ui.graphics_windows.graphics_window import NanoVNAGraphics

        stop_realtime = safe_import("NanoVNA_UTN_Toolkit.shared.utils.real_time.real_time", "stop_realtime")

        try:
            stop_realtime(self)
        except:
            pass

        # Create graphics window with VNA device if available
        self.graphics_window = NanoVNAGraphics(vna_device=self.vna_device) if self.vna_device else NanoVNAGraphics()
        
        # Show graphics window
        self.graphics_window.show()
        logging.info("Graphics window opened successfully")

        # Close wizard
        self.close()
        
    except Exception as e:
        logging.error(f"Error returning to graphics window: {e}")
        QMessageBox.critical(
            self,
            "Error",
            f"Failed to return to graphics window: {str(e)}"
        )

# --- Navigation Handlers -------------------------------------------------

def next_step(self, parent = None):
    self.next_button.setEnabled(False)

    if self.current_step == 0:
        if not self.selected_method:
            return
        show_step_screen(self, 1)
    else:
        steps = get_steps_for_method(self)
        if self.current_step < len(steps):
            show_step_screen(self, self.current_step + 1, parent = parent)
        else:
            show_step_screen(self, self.current_step + 1, parent = parent)

    # --- Control de visibilidad del botón "Save Calibration" ---
    if (
        (self.selected_method == "Thru Normalization" and self.current_step == 1)
        or (self.selected_method == "Open/Short Normalization" and self.current_step == 1)
        or (self.selected_method == "OSM (Open - Short - Match)" and self.current_step == 3)
        or (self.selected_method == "1-Port+N" and self.current_step == 4)
        or (self.selected_method == "Enhanced-Response" and self.current_step == 4)
    ):
        self.save_button.setVisible(True)
    else:
        self.save_button.setVisible(False)

def previous_step(self):
    self.save_button.setVisible(False)
    if self.current_step <= 1:
        show_first_screen(self)
        self.next_button.setEnabled(False)
    else:
        show_step_screen(self, self.current_step - 1)
        
def show_first_screen(self):
    """Initial screen: Calibration Methods dropdown (aligned near top)."""
    clear_content(self)

    self.selected_method = None
    self.selected_standard = "open"
    self.next_button.setEnabled(False)
    self.save_button.setVisible(False)

    if self.osm_calibration:
        self.osm_calibration.clear_all_measurements()
    if self.thru_calibration:
        self.thru_calibration.clear_all_measurements()
    if hasattr(self, 'os_calibration') and self.os_calibration:
        self.os_calibration.clear_all_measurements()

    self.calibration_status_widgets = {}

    self.next_button.setText("▶▶")
    try:
        self.next_button.clicked.disconnect()
    except Exception:
        pass
    self.next_button.clicked.connect(lambda: next_step(self))

    _theme = get_settings(
        "INI/dut_measurement/dark_light_config/dark_light_config.ini",
        "shared/utils/dark_light_mode/dark_light_config.ini",
        Path(__file__).resolve()
    )
    _is_dark = not _theme.value("Dark_Light/is_dark_mode", False, type=bool)
    if _is_dark:
        _CARD = "QWidget#card { background-color: #252538; border: 1px solid #383850; border-radius: 10px; }"
        _sep_color = "#383850"
        _sep_inner = "#2a2a3e"
        _secondary_color = "#999999"
        _muted_color = "#666666"
        _spinbox_style = """
            QSpinBox, QDoubleSpinBox {
                background-color: #252538;
                color: white;
                border-radius: 8px;
                font-size: 12px;
                min-height: 20px;
                padding: 4px;
            }
            QSpinBox:hover, QDoubleSpinBox:hover { background-color: #363650; }
            QSpinBox:focus, QDoubleSpinBox:focus { background-color: #363650; border: 2px solid #4CAF50; }
            QSpinBox::up-button, QSpinBox::down-button,
            QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
                background-color: #363650;
                border: 1px solid #383850;
                border-radius: 3px;
                width: 16px;
            }
            QSpinBox::up-button:hover, QSpinBox::down-button:hover,
            QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover { background-color: #5d5d69; }
            QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
                image: none; border-left: 2px solid transparent;
                border-right: 2px solid transparent;
                border-bottom: 3px solid white; width: 0px; height: 0px;
            }
            QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
                image: none; border-left: 2px solid transparent;
                border-right: 2px solid transparent;
                border-top: 3px solid white; width: 0px; height: 0px;
            }
        """
    else:
        _CARD = "QWidget#card { background-color: #e8e8f4; border: 1px solid #c4c4d8; border-radius: 10px; }"
        _sep_color = "#c4c4d8"
        _sep_inner = "#dcdcf0"
        _secondary_color = "#5a5a78"
        _muted_color = "#8888aa"
        _spinbox_style = """
            QSpinBox, QDoubleSpinBox {
                background-color: #f8f8ff;
                color: #1e1e2e;
                border-radius: 8px;
                font-size: 12px;
                min-height: 20px;
                padding: 4px;
                border: 1px solid #c4c4d8;
            }
            QSpinBox:hover, QDoubleSpinBox:hover { background-color: #ebebf5; }
            QSpinBox:focus, QDoubleSpinBox:focus { background-color: #eef0ff; border: 2px solid #4d90fe; }
            QSpinBox::up-button, QSpinBox::down-button,
            QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
                background-color: #e0e0f0;
                border: 1px solid #c4c4d8;
                border-radius: 3px;
                width: 16px;
            }
            QSpinBox::up-button:hover, QSpinBox::down-button:hover,
            QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover { background-color: #d0d0e8; }
            QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
                image: none; border-left: 2px solid transparent;
                border-right: 2px solid transparent;
                border-bottom: 3px solid #1e1e1e; width: 0px; height: 0px;
            }
            QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
                image: none; border-left: 2px solid transparent;
                border-right: 2px solid transparent;
                border-top: 3px solid #1e1e1e; width: 0px; height: 0px;
            }
        """

    def _hsep_line(color=None):
        line = QWidget()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background-color: {color or _sep_color}; border: none;")
        return line

    top_container = QVBoxLayout()
    top_container.setSpacing(14)
    top_container.setContentsMargins(0, 0, 0, 0)

    # ================================================
    # CARD 1: Calibration Methods
    # ================================================
    methods_card = QWidget()
    methods_card.setObjectName("card")
    methods_card.setStyleSheet(_CARD)
    mcl = QVBoxLayout(methods_card)
    mcl.setContentsMargins(20, 20, 20, 20)
    mcl.setSpacing(0)

    label = QLabel(f"{self.dut_wizard_ui_title}")
    label.setStyleSheet("font-size: 18px; font-weight: bold; border: none; background: transparent;")
    label.setAlignment(Qt.AlignCenter)
    mcl.addWidget(label)
    mcl.addSpacing(8)
    mcl.addWidget(_hsep_line())
    mcl.addSpacing(12)

    methods_description = QLabel(
        "Calibration methods are used to correct measurement errors in the system. "
        "They include techniques for reflection (S11) calibration and transmission (S21) calibration, "
        "allowing accurate compensation of system imperfections."
    )
    methods_description.setStyleSheet(f"font-size: 13px; border: none; background: transparent; color: {_secondary_color};")
    methods_description.setWordWrap(True)
    mcl.addWidget(methods_description)
    mcl.addSpacing(14)

    self.freq_dropdown = QComboBox()
    self.freq_dropdown.setFixedWidth(600)
    self.freq_dropdown.addItem(self.dut_wizard_ui_label_method_selection)
    self.freq_dropdown.model().item(0).setEnabled(False)
    self.freq_dropdown.model().item(0).setForeground(QColor("#777777"))
    self.freq_dropdown.setStyleSheet("""
        QComboBox { qproperty-alignment: 'AlignCenter'; }
        QComboBox { text-align: center; }
    """)
    self.freq_dropdown.setItemDelegate(CenterDelegate(self.freq_dropdown))
    self.freq_dropdown.addItems([
        "OSM (Open - Short - Match)",
        "Open/Short Normalization",
        "Thru Normalization",
        "1-Port+N",
        "Enhanced-Response"
    ])
    self.freq_dropdown.currentIndexChanged.connect(
        lambda index: (
            setattr(self, "selected_method", self.freq_dropdown.currentText()),
            self.next_button.setEnabled(index > 0),
        )
    )

    dropdown_layout = QHBoxLayout()
    dropdown_layout.setContentsMargins(0, 0, 0, 0)
    dropdown_layout.addStretch()
    dropdown_layout.addWidget(self.freq_dropdown)
    dropdown_layout.addStretch()
    mcl.addLayout(dropdown_layout)
    mcl.addSpacing(16)

    mcl.addWidget(_hsep_line(_sep_inner))
    mcl.addSpacing(10)

    inner_ref_lbl = QLabel("Calibration Methods by Parameter")
    inner_ref_lbl.setStyleSheet(f"font-size: 12px; color: {_muted_color}; background: transparent; border: none;")
    mcl.addWidget(inner_ref_lbl)
    mcl.addSpacing(14)

    def _lbl(text):
        l = QLabel(text)
        l.setAlignment(Qt.AlignCenter)
        l.setStyleSheet("font-size: 12px; border: none; background: transparent;")
        return l

    methods_row = QWidget()
    methods_row.setStyleSheet("background: transparent;")
    main_row_layout = QHBoxLayout(methods_row)
    main_row_layout.setContentsMargins(0, 0, 0, 0)
    main_row_layout.setAlignment(Qt.AlignHCenter | Qt.AlignTop)

    s11_box = QVBoxLayout()
    s11_box.setSpacing(6)
    s11_box.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
    s11_title = QLabel("S11 (reflection)")
    s11_title.setStyleSheet("font-weight: bold; font-size: 13px; border: none; background: transparent;")
    s11_title.setAlignment(Qt.AlignCenter)
    s11_box.addWidget(s11_title)
    s11_box.addWidget(_lbl("OSM (Open - Short - Match)"))
    s11_box.addWidget(_lbl("Normalization Open or Short"))

    s11_s21_box = QVBoxLayout()
    s11_s21_box.setSpacing(6)
    s11_s21_box.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
    s11_s21_title = QLabel("S11 (reflection) and S21 (transmission)")
    s11_s21_title.setStyleSheet("font-weight: bold; font-size: 13px; border: none; background: transparent;")
    s11_s21_title.setAlignment(Qt.AlignCenter)
    s11_s21_box.addWidget(s11_s21_title)
    s11_s21_box.addWidget(_lbl("1-Port+N"))
    s11_s21_box.addWidget(_lbl("Enhanced-Response"))

    s21_box = QVBoxLayout()
    s21_box.setSpacing(6)
    s21_box.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
    s21_title = QLabel("S21 (transmission)")
    s21_title.setStyleSheet("font-weight: bold; font-size: 13px; border: none; background: transparent;")
    s21_title.setAlignment(Qt.AlignCenter)
    s21_box.addWidget(s21_title)
    s21_box.addWidget(_lbl("Normalization Thru"))

    main_row_layout.addStretch()
    main_row_layout.addLayout(s11_box)
    main_row_layout.addSpacing(40)
    main_row_layout.addLayout(s11_s21_box)
    main_row_layout.addSpacing(40)
    main_row_layout.addLayout(s21_box)
    main_row_layout.addStretch()

    mcl.addWidget(methods_row)

    # ================================================
    # CARD 2: Sweep Settings
    # ================================================
    sweep_card = QWidget()
    sweep_card.setObjectName("card")
    sweep_card.setStyleSheet(_CARD)
    scl = QVBoxLayout(sweep_card)
    scl.setContentsMargins(20, 20, 20, 20)
    scl.setSpacing(0)

    label_sweep_title = QLabel("Sweep Settings")
    label_sweep_title.setStyleSheet("font-size: 18px; font-weight: bold; border: none; background: transparent;")
    label_sweep_title.setAlignment(Qt.AlignCenter)
    scl.addWidget(label_sweep_title)
    scl.addSpacing(8)
    scl.addWidget(_hsep_line())
    scl.addSpacing(12)

    sweep_layout = QFormLayout()
    sweep_layout.setVerticalSpacing(12)
    sweep_layout.setHorizontalSpacing(16)

    def _sb_container(spinbox):
        apply_borderless_spinbox_style(spinbox, padding="0px 2px")
        c = QFrame()
        c.setObjectName("spinboxContainer")
        cl = QHBoxLayout(c); cl.setContentsMargins(4, 0, 0, 0); cl.setSpacing(0)
        u = QPushButton("▲"); u.setObjectName("spinboxUpBtn"); u.setFixedSize(16, 11); u.clicked.connect(spinbox.stepUp)
        d = QPushButton("▼"); d.setObjectName("spinboxDownBtn"); d.setFixedSize(16, 11); d.clicked.connect(spinbox.stepDown)
        col = QVBoxLayout(); col.setSpacing(1); col.setContentsMargins(3, 0, 0, 0); col.addWidget(u); col.addWidget(d)
        cl.addWidget(spinbox, 1); cl.addLayout(col)
        return c

    start_freq_layout = QHBoxLayout()
    start_freq_layout.setSpacing(10)
    self.start_freq_input = QDoubleSpinBox()
    self.start_freq_input.setDecimals(4)
    self.start_freq_input.setValue(50)
    start_freq_layout.addWidget(_sb_container(self.start_freq_input), 1)
    self.start_freq_unit = QComboBox()
    self.start_freq_unit.addItems(["Hz", "kHz", "MHz", "GHz"])
    self.start_freq_unit.setCurrentText("kHz")
    self.start_freq_unit.setItemDelegate(CenterDelegate(self.start_freq_unit))
    start_freq_layout.addWidget(self.start_freq_unit, 1)
    label_start_freq = QLabel(f"{self.dut_wizard_ui_start_freq}")
    label_start_freq.setStyleSheet("border: none; background: transparent;")
    sweep_layout.addRow(label_start_freq, start_freq_layout)

    stop_freq_layout = QHBoxLayout()
    stop_freq_layout.setSpacing(10)
    self.stop_freq_input = QDoubleSpinBox()
    self.stop_freq_input.setDecimals(4)
    self.stop_freq_input.setValue(1.5)
    stop_freq_layout.addWidget(_sb_container(self.stop_freq_input), 1)
    self.stop_freq_unit = QComboBox()
    self.stop_freq_unit.addItems(["Hz", "kHz", "MHz", "GHz"])
    self.stop_freq_unit.setCurrentText("GHz")
    self.stop_freq_unit.setItemDelegate(CenterDelegate(self.stop_freq_unit))
    stop_freq_layout.addWidget(self.stop_freq_unit, 1)
    label_stop_freq = QLabel(f"{self.dut_wizard_ui_stop_freq}")
    label_stop_freq.setStyleSheet("border: none; background: transparent;")
    sweep_layout.addRow(label_stop_freq, stop_freq_layout)

    self.steps_input = SmartDatapointsSpinBox()
    self.steps_input.setMinimum(1)
    self.steps_input.setMaximum(32000)
    self.steps_input.setValue(101)
    label_steps = QLabel(f"{self.dut_wizard_ui_steps}")
    label_steps.setStyleSheet("border: none; background: transparent;")
    sweep_layout.addRow(label_steps, _sb_container(self.steps_input))

    if getattr(self, 'vna_device', None):
        self.freq_min_hz, self.freq_max_hz = get_frequency_limits(self)
    else:
        # No device — remove limits so spinboxes stay free
        for _attr in ('freq_min_hz', 'freq_max_hz'):
            if hasattr(self, _attr):
                delattr(self, _attr)
    update_device_limits(self)
    update_spinbox_range(self, self.start_freq_input, self.start_freq_unit.currentText())
    update_spinbox_range(self, self.stop_freq_input, self.stop_freq_unit.currentText())

    self.start_freq_input.valueChanged.connect(lambda: on_frequency_changed_range(self))
    self.start_freq_unit.currentTextChanged.connect(lambda unit: update_spinbox_range(self, self.start_freq_input, unit))
    self.start_freq_unit.currentTextChanged.connect(lambda: on_frequency_changed_range(self))
    self.stop_freq_input.valueChanged.connect(lambda: on_frequency_changed_range(self))
    self.stop_freq_unit.currentTextChanged.connect(lambda unit: update_spinbox_range(self, self.stop_freq_input, unit))
    self.stop_freq_unit.currentTextChanged.connect(lambda: on_frequency_changed_range(self))
    self.steps_input.valueChanged.connect(lambda: update_sweep_config(self))

    sweep_description = QLabel(
        "Sweep settings define the frequency range and resolution used for all measurements. "
        "The selected values directly affect both reflection and transmission results."
    )
    sweep_description.setStyleSheet(f"font-size: 13px; border: none; background: transparent; color: {_secondary_color};")
    sweep_description.setWordWrap(True)
    scl.addWidget(sweep_description)
    scl.addSpacing(16)

    scl.addLayout(sweep_layout)

    # ================================================
    # FINAL LAYOUT
    # ================================================
    top_container.addWidget(methods_card)
    top_container.addWidget(sweep_card)

    self.content_layout.addLayout(top_container)

    self.back_button.setVisible(True)
    self.back_button.setText("◀◀")
    try:
        self.back_button.clicked.disconnect()
    except Exception:
        pass

    if self.caller == "welcome":
        self.back_button.clicked.connect(lambda: return_to_welcome(self))
    elif self.caller == "graphics":
        self.back_button.clicked.connect(lambda: return_to_graphics(self))

    self.current_step = 0

def show_step_screen(self, step, parent = None):
    """Show the given step with left info panel and right Smith chart."""
    clear_main_content(self)
    self.calibration_status_widgets = {}
    steps = get_steps_for_method(self)

    # Pantalla final
    if step > len(steps):
        final_label = QLabel("Calibration Finished!")
        final_label.setAlignment(Qt.AlignCenter)
        final_label.setStyleSheet("font-size: 20px; font-weight: bold;")
        self.content_layout.addWidget(final_label)
        self.back_button.setVisible(True)
        self.next_button.setVisible(False)
        self.current_step = step
        return

    # Panel izquierdo
    self.left_panel_widget = QWidget()
    left_layout = QVBoxLayout(self.left_panel_widget)
    left_layout.setAlignment(Qt.AlignTop)
    info_label = QLabel(f"{self.dut_wizard_ui_steps_title} {self.selected_method}\nStep {step}/{len(steps)}")
    info_label.setAlignment(Qt.AlignCenter)
    info_label.setStyleSheet("font-size: 18px; font-weight: bold; padding: 8px;")
    left_layout.addWidget(info_label)
    
    # Determine which standard is being measured for OSM
    step_name = "UNKNOWN"
    if self.selected_method == "OSM (Open - Short - Match)":
        if step == 1:
            step_name = "OPEN"
        elif step == 2:
            step_name = "SHORT"
        elif step == 3:
            step_name = "MATCH"

    if self.selected_method == "Thru Normalization":
        if step == 1:
            step_name = "THRU"

    if self.selected_method == "Open/Short Normalization":
        if step == 1:
            combo = getattr(self, "_os_standard_combo", None)
            if combo is not None and isValid(combo):
                step_name = combo.currentText()
            else:
                step_name = "OPEN"

    if self.selected_method == "1-Port+N":
        if step == 1:
            step_name = "OPEN"
        elif step == 2:
            step_name = "SHORT"
        elif step == 3:
            step_name = "MATCH"
        elif step == 4:
            step_name = "THRU"

    if self.selected_method == "Enhanced-Response":
        if step == 1:
            step_name = "OPEN"
        elif step == 2:
            step_name = "SHORT"
        elif step == 3:
            step_name = "MATCH"
        elif step == 4:
            step_name = "THRU"
    
    # Check if this standard has already been measured — scoped to active method
    is_measured = False
    if self.selected_method == "OSM (Open - Short - Match)":
        if self.osm_calibration:
            is_measured = self.osm_calibration.is_standard_measured(step_name.lower())
    elif self.selected_method == "Thru Normalization":
        if self.thru_calibration:
            is_measured = self.thru_calibration.is_standard_measured(step_name.lower())
    elif self.selected_method in ("1-Port+N", "Enhanced-Response"):
        # Steps 1-3 (Open/Short/Match) live in osm_calibration; step 4 (Thru) in thru_calibration
        if step == 4 and self.thru_calibration:
            is_measured = self.thru_calibration.is_standard_measured(step_name.lower())
        elif self.osm_calibration:
            is_measured = self.osm_calibration.is_standard_measured(step_name.lower())
    if self.selected_method == "Open/Short Normalization":
        if hasattr(self, 'os_calibration') and self.os_calibration:
            is_measured = self.os_calibration.is_standard_measured(step_name.lower())

    if self.selected_method == "Open/Short Normalization":
        # Standard selector combo (OPEN / SHORT)
        _os_row = QHBoxLayout()
        _os_row.setSpacing(8)
        _os_sel_lbl = QLabel("Normalize with:")
        _os_sel_lbl.setStyleSheet("font-size: 13px; color: #aaaaaa;")
        _os_combo = QComboBox()
        _os_combo.addItem("OPEN")
        _os_combo.addItem("SHORT")
        _os_combo.setFixedHeight(28)
        _os_combo.setFixedWidth(120)
        _os_combo.setStyleSheet("font-size: 13px;")
        _os_row.addStretch(1)
        _os_row.addWidget(_os_sel_lbl)
        _os_row.addWidget(_os_combo)
        _os_row.addStretch(1)
        left_layout.addLayout(_os_row)
        # Store on self so the measure button lambda can read the current selection
        self._os_standard_combo = _os_combo

        if is_measured:
            _measured_std = getattr(self, '_os_last_standard', 'Open/Short')
            instruction_text = f"{_measured_std} standard already measured ✓"
            instruction_style = "font-size: 14px; padding: 8px; color: lightgreen;"
        else:
            instruction_text = "Select OPEN or SHORT above, then press Measure"
            instruction_style = "font-size: 14px; padding: 8px; color: yellow;"
    else:
        if is_measured:
            instruction_text = f"{step_name} standard already measured ✓"
            instruction_style = "font-size: 14px; padding: 8px; color: lightgreen;"
        else:
            instruction_text = f"{self.dut_wizard_ui_instruction_text.format(step_name=step_name)}"
            instruction_style = "font-size: 14px; padding: 8px; color: yellow;"

    instruction_label = QLabel(instruction_text)
    instruction_label.setAlignment(Qt.AlignCenter)
    instruction_label.setStyleSheet(instruction_style)
    instruction_label.setWordWrap(True)
    left_layout.addWidget(instruction_label)

    # Button to perform measurement
    measure_button = QPushButton(f"{self.dut_wizard_ui_re_measure_label_button}" if is_measured else f"{self.dut_wizard_ui_measure_label_button}")
    measure_button.setStyleSheet("font-size: 16px; padding: 10px; font-weight: bold;")
    if self.selected_method == "Open/Short Normalization":
        measure_button.clicked.connect(
            lambda: perform_calibration_measurement(
                self, step, self._os_standard_combo.currentText()
            )
        )
    else:
        measure_button.clicked.connect(lambda: perform_calibration_measurement(self, step, step_name))
    left_layout.addWidget(measure_button)
    
    # Status label to show measurement state
    if is_measured:
        _status_name = "Open/Short" if self.selected_method == "Open/Short Normalization" else step_name
        status_text = f"{_status_name} measurement complete"
        status_style = "font-size: 12px; padding: 4px; color: lightgreen;"
    else:
        status_text = f"{self.dut_wizard_ui_label_measure}"
        status_style = "font-size: 12px; padding: 4px;"
        
    self.status_label = QLabel(status_text)
    self.status_label.setAlignment(Qt.AlignCenter)
    self.status_label.setStyleSheet(status_style)
    left_layout.addWidget(self.status_label)
    
    # Measurement completion status
    if self.osm_calibration and self.selected_method == "OSM (Open - Short - Match)" or self.selected_method == "1-Port+N" or self.selected_method == "Enhanced-Response":
        status = self.osm_calibration.get_completion_status()
        
        status_label = QLabel(f"{self.dut_wizard_ui_calibration_status}")
        status_label.setStyleSheet("font-size: 16px; font-weight: bold; margin-top: 10px;")
        left_layout.addWidget(status_label)
        
        # Store references to status widgets for later updates
        self.calibration_status_widgets = {}
        
        for standard, completed in status.items():
            if standard == 'complete':
                continue
            icon = "✓" if completed else "✗"
            color = "green" if completed else "red"
            status_text = 'Completed' if completed else 'Pending'
            label = QLabel(f"{icon} {standard.upper()}: {status_text}")
            label.setStyleSheet(f"font-size: 14px; color: {color}; margin-left: 10px;")
            left_layout.addWidget(label)
            
            # Store reference for later updates
            self.calibration_status_widgets[standard] = label

    # Measurement completion status
    if self.thru_calibration and self.selected_method == "Thru Normalization" or self.selected_method == "1-Port+N" or self.selected_method == "Enhanced-Response":
        status = self.thru_calibration.get_completion_status()

        if self.selected_method == "Thru Normalization":
            status_label = QLabel(f"{self.dut_wizard_ui_calibration_status}")
            status_label.setStyleSheet("font-size: 16px; font-weight: bold; margin-top: 10px;")
            left_layout.addWidget(status_label)

        # Store references to status widgets for later updates
        self.calibration_status_widgets = {}

        for standard, completed in status.items():
            if standard == 'complete':
                continue
            icon = "✓" if completed else "✗"
            color = "green" if completed else "red"
            status_text = 'Completed' if completed else 'Pending'
            label = QLabel(f"{icon} {standard.upper()}: {status_text}")
            label.setStyleSheet(f"font-size: 14px; color: {color}; margin-left: 10px;")
            left_layout.addWidget(label)

            # Store reference for later updates
            self.calibration_status_widgets[standard] = label

    # Measurement completion status — Open/Short Normalization
    if self.os_calibration and self.selected_method == "Open/Short Normalization":
        status = self.os_calibration.get_completion_status()

        status_label = QLabel(f"{self.dut_wizard_ui_calibration_status}")
        status_label.setStyleSheet("font-size: 16px; font-weight: bold; margin-top: 10px;")
        left_layout.addWidget(status_label)

        self.calibration_status_widgets = {}

        for standard, completed in status.items():
            if standard == 'complete':
                continue
            icon = "✓" if completed else "✗"
            color = "green" if completed else "red"
            status_text = 'Completed' if completed else 'Pending'
            label = QLabel(f"{icon} {standard.upper()}: {status_text}")
            label.setStyleSheet(f"font-size: 14px; color: {color}; margin-left: 10px;")
            left_layout.addWidget(label)
            self.calibration_status_widgets[standard] = label

    left_layout.addStretch()

    # Panel derecho: Smith chart con canvas de matplotlib usando utils consolidadas
    self.right_panel_widget = QWidget()
    right_layout = QVBoxLayout(self.right_panel_widget)

    # Use consolidated Smith chart creation
    from NanoVNA_UTN_Toolkit.utils.smith_chart_utils import create_wizard_smith_chart
    from NanoVNA_UTN_Toolkit.utils.magnitude_chat_utils import create_wizard_magnitude_chart

    if step_name == "OPEN" or "SHORT" or "MATCH":
        fig, ax, canvas = create_wizard_smith_chart(
            start_freq=get_sweep_start_frequency(self),
            stop_freq=get_sweep_stop_frequency(self),
            num_points=get_sweep_steps(self),
            container_layout=right_layout,
            figsize=(8, 8)  # Significantly larger square aspect ratio for better visibility
        )
        # Store references for later updates
        self.current_fig = fig
        self.current_canvas = canvas
        self.current_ax = ax

    if step_name == "THRU":
        while right_layout.count():
            item = right_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)

        fig_magnitude, ax_magnitude, canvas_magnitude = create_wizard_magnitude_chart(
            start_freq=get_sweep_start_frequency(self),
            stop_freq=get_sweep_stop_frequency(self),
            num_points=get_sweep_steps(self),
            container_layout=right_layout,
            figsize=(5, 5)  # Significantly larger square aspect ratio for better visibility
        )

        # Store references for later updates
        self.current_fig_magnitude = fig_magnitude
        self.current_canvas_magnitude = canvas_magnitude
        self.current_ax_magnitude = ax_magnitude

    # Layout horizontal
    panel_row = QHBoxLayout()
    panel_row.addWidget(self.left_panel_widget, 2)
    panel_row.addWidget(self.right_panel_widget, 2)
    self.content_layout.addLayout(panel_row)

    # Show only the measurement for the current step if it exists
    if self.osm_calibration and self.selected_method == "OSM (Open - Short - Match)":
        show_current_step_measurement(self, step)

    if self.thru_calibration and self.selected_method == "Thru Normalization":
        show_current_step_measurement(self, step)

    if hasattr(self, 'os_calibration') and self.os_calibration and self.selected_method == "Open/Short Normalization":
        show_current_step_measurement(self, step)

    if self.selected_method in ("Enhanced-Response", "1-Port+N"):
        show_current_step_measurement(self, step)

    self.current_step = step
    self.back_button.setVisible(step > 0)
    
    # Configure back button to use previous_step instead of return_to_welcome
    if step > 0:
        try:
            self.back_button.clicked.disconnect()
        except Exception:
            pass
        self.back_button.clicked.connect(lambda: previous_step(self))

    try:
        self.next_button.clicked.disconnect(lambda: next_step(self))
    except (TypeError, RuntimeError):
        pass
    try:
        self.next_button.clicked.disconnect(lambda: finish_wizard(self, parent = parent))
    except (TypeError, RuntimeError):
        pass

    if step == len(steps):
        self.save_button.setVisible(True)
        self.next_button.setText(f"{self.dut_wizard_ui_label_finish_button}")
        try:
            self.next_button.clicked.disconnect()
        except Exception:
            pass
        self.next_button.clicked.connect(lambda: finish_wizard(self))
    else:
        self.save_button.setVisible(False)
        self.next_button.setText("▶▶")
        try:
            self.next_button.clicked.disconnect()
        except Exception:
            pass
        self.next_button.clicked.connect(lambda: next_step(self))

    # Re-enable ▶▶ if this step was already measured (e.g. user navigated back)
    if is_measured:
        self.next_button.setEnabled(True)