"""
Sweep Options window for NanoVNA devices.
Allows configuration of frequency start/stop, segments, and displays calculated values.
"""
from NanoVNA_UTN_Toolkit.utils import safe_import
import os
import sys
import logging
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (
    QLabel, QMainWindow, QVBoxLayout, QWidget,
    QPushButton, QHBoxLayout, QGroupBox,
    QSpinBox, QDoubleSpinBox, QFormLayout,
    QApplication, QMessageBox, QComboBox, QToolTip,
    QAbstractButton, QFrame, QStyledItemDelegate,
)
from PySide6.QtGui import QIcon, QValidator
from pathlib import Path

from NanoVNA_UTN_Toolkit.shared.utils.dark_light_mode.spinbox_style import apply_borderless_spinbox_style

# Import dark-light mode toggle function with error handling to log issues without crashing the application

dark_light_config = safe_import("NanoVNA_UTN_Toolkit.shared.utils.dark_light_mode.light_dark_mode", "dark_light_config")

get_settings = safe_import("NanoVNA_UTN_Toolkit.shared.utils.resources.settings_utils", "get_settings")

load_sweep_configuration, update_sweep_info_label = safe_import("NanoVNA_UTN_Toolkit.modules.dut_measurement.ui.sweep_window.sweep_utils.sweep_utils", "load_sweep_configuration", "update_sweep_info_label")

apply_window_icon = safe_import("NanoVNA_UTN_Toolkit.shared.utils.icon.app_icon", "apply_window_icon")

DutResourceLoader = safe_import("NanoVNA_UTN_Toolkit.shared.resources.dut_resource_loader", "DutResourceLoader")

# -------------------------------------------------------------------------------------------------------------------------------- #

class CenterDelegate(QStyledItemDelegate):
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.displayAlignment = Qt.AlignCenter

# -------------------------------------------------------------------------------------------------------------------------------- #

class SmartDatapointsSpinBox(QSpinBox):
    """
    Custom SpinBox that jumps between valid datapoints instead of incrementing by 1.
    """
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._free_mode = True
        self.valid_datapoints = []
        # Don't call setSingleStep here to avoid triggering validate before setup is complete
        
    def set_valid_datapoints(self, valid_points):
        """Set the valid datapoints for this device."""
        if valid_points and len(valid_points) > 0:
            self._free_mode = False
            self.valid_datapoints = sorted(list(valid_points))
            self.setMinimum(min(self.valid_datapoints))
            self.setMaximum(max(self.valid_datapoints))
            self.setSingleStep(1)
            logging.info(f"[SmartDatapointsSpinBox] Set valid datapoints: {self.valid_datapoints}")

    def set_free_mode(self, min_pts=1, max_pts=32000):
        """Allow any integer — used when the device doesn't report valid_datapoints."""
        self._free_mode = True
        self.valid_datapoints = []
        self.setMinimum(min_pts)
        self.setMaximum(max_pts)
        self.setSingleStep(1)
        logging.info("[SmartDatapointsSpinBox] Free mode enabled")
        
    def stepBy(self, steps):
        """Override stepBy to jump between valid datapoints, or +1 in free mode."""
        if getattr(self, '_free_mode', False) or not self.valid_datapoints:
            super().stepBy(steps)
            return
        current_value = self.value()
        try:
            if current_value in self.valid_datapoints:
                current_index = self.valid_datapoints.index(current_value)
            else:
                current_index = min(range(len(self.valid_datapoints)),
                                    key=lambda i: abs(self.valid_datapoints[i] - current_value))
            new_index = max(0, min(current_index + steps, len(self.valid_datapoints) - 1))
            new_value = self.valid_datapoints[new_index]
            logging.info(f"[SmartDatapointsSpinBox] Stepping from {current_value} to {new_value}")
            self.setValue(new_value)
        except Exception as e:
            logging.error(f"[SmartDatapointsSpinBox] Error in stepBy: {e}")
            super().stepBy(steps)

    def textFromValue(self, value):
        """Display the value; in constrained mode snap to nearest valid point."""
        if getattr(self, '_free_mode', False) or not self.valid_datapoints:
            return str(value)
        if value in self.valid_datapoints:
            return str(value)
        closest = min(self.valid_datapoints, key=lambda x: abs(x - value))
        return str(closest)

    def valueFromText(self, text):
        """Accept any integer in free mode; snap to nearest valid point otherwise."""
        try:
            typed_value = int(text.strip())
        except ValueError:
            return self.value()
        if getattr(self, '_free_mode', False) or not self.valid_datapoints:
            return typed_value
        closest = min(self.valid_datapoints, key=lambda x: abs(x - typed_value))
        logging.info(f"[SmartDatapointsSpinBox] User typed {typed_value}, snapping to {closest}")
        return closest
    
    def validate(self, text, pos):
        """Override validation to be more lenient during typing."""
        # Allow partial numbers during typing
        if text.replace(" steps", "").strip().isdigit() or text == "":
            return (QValidator.State.Acceptable, text, pos)
        return (QValidator.State.Invalid, text, pos)

# ---------------------------------------------------------------------------------------------------------------- #

class SweepOptionsWindow(QMainWindow):
    def __init__(self, parent: None, vna_device=None, lang="en"):
        super().__init__(parent)

#------------------------------------------------------------------------------------------------------------------------------------------

        # Dark-Light mode settings

        dark_light_config(self)

#------------------------------------------------------------------------------------------------------------------------------------------

        # Load translations
        try:
            resourceLoader = DutResourceLoader(
                self_window=self,
                module="dut_measurement",
                lang=lang,
                json_resource="dut_measurement_sweep_options.json"
            )
            resourceLoader.load_dut_sweep_options_resources()
        except Exception as e:
            logging.warning(f"[SweepOptionsWindow] Could not load translations: {e}")
            self._set_default_ui_strings()

#------------------------------------------------------------------------------------------------------------------------------------------

        self.last_start_value = 50
        self.last_stop_value  = 1.5
        self._prev_start_unit = "kHz"
        self._prev_stop_unit  = "GHz"

        self.main_window = parent

        # Store VNA device reference
        self.vna_device = vna_device
        
        # Log sweep options window initialization
        logging.info("[sweep_options_window.__init__] Initializing sweep options window")
        if vna_device:
            device_type = type(vna_device).__name__
            logging.info(f"[sweep_options_window.__init__] VNA device provided: {device_type}")
            if hasattr(vna_device, 'sweep_points_min') and hasattr(vna_device, 'sweep_points_max'):
                logging.info(f"[sweep_options_window.__init__] Device sweep limits: {vna_device.sweep_points_min} to {vna_device.sweep_points_max}")
            else:
                logging.warning(f"[sweep_options_window.__init__] Device {device_type} has no sweep_points_min/max attributes")
                logging.warning(f"[sweep_options_window.__init__] Available device attributes: {[attr for attr in dir(vna_device) if not attr.startswith('_')][:10]}...")
        else:
            logging.warning("[sweep_options_window.__init__] No VNA device provided - using default limits")
        
        # Load configuration for sweep settings and frequency range parameters
        self.settings = get_settings(
            "INI/dut_measurement/sweep_config/sweep_config.ini",
            "modules/dut_measurement/ui/sweep_window/sweep_config/sweep_config.ini", 
            Path(__file__).resolve()        
        )
        
        # Load maximum frequency limit from config
        self.max_frequency_hz = self.load_max_frequency()
        
        # Get sweep points limits from VNA device
        self.sweep_points_min, self.sweep_points_max = self.get_sweep_points_limits()
        
        # Get frequency limits from VNA device
        self.freq_min_hz, self.freq_max_hz = self.get_frequency_limits()
        
        # Store original values for cancel functionality
        self.original_values = {}
        
        # Flag to prevent auto-saving during initialization
        self._loading_settings = True
        
        self.init_ui(self.main_window)
        self.load_settings()
        
        # Enable auto-saving after initialization is complete
        self._loading_settings = False
        
        self.store_original_values()  # Store values after loading
        self.calculate_derived_values()
        
    def _set_default_ui_strings(self):
        self.sweep_opt_ui_window_title    = "NanoVNA UTN Toolkit - Sweep Options"
        self.sweep_opt_ui_freq_group      = "Frequency Configuration"
        self.sweep_opt_ui_start_freq      = "Start Frequency:"
        self.sweep_opt_ui_stop_freq       = "Stop Frequency:"
        self.sweep_opt_ui_steps           = "Steps:"
        self.sweep_opt_ui_calc_group      = "Calculated Values"
        self.sweep_opt_ui_center_freq     = "Center Frequency:"
        self.sweep_opt_ui_span            = "Span:"
        self.sweep_opt_ui_hz_step         = "Hz/step:"
        self.sweep_opt_ui_btn_apply       = "Apply"
        self.sweep_opt_ui_btn_cancel      = "Cancel"
        self.sweep_opt_ui_btn_reset       = "Reset to Defaults"
        self.sweep_opt_ui_device_label    = "Device: {name} (Min: {min}, Max: {max})"
        self.sweep_opt_ui_no_device_label = "No device detected (Default range: {min}-{max})"
        self.sweep_opt_ui_err_inv_range_title = "Invalid Range"
        self.sweep_opt_ui_err_inv_range_msg   = "Start frequency must be less than stop frequency."
        self.sweep_opt_ui_err_inv_steps_title = "Invalid Steps"
        self.sweep_opt_ui_err_inv_steps_msg   = "Number of steps must be between {min} and {max} for {device}."
        self.sweep_opt_ui_reset_title     = "Reset to Defaults"
        self.sweep_opt_ui_reset_msg       = "Are you sure you want to reset all values to defaults?"

    def load_max_frequency(self):
        """Load maximum frequency limit from config.ini file."""
        default_max_freq = 6e9  # 6 GHz default
        max_freq_val = self.settings.value("Limits/MaxFrequencyHz", default_max_freq)
        try:
            return float(str(max_freq_val)) if max_freq_val is not None else default_max_freq
        except (ValueError, TypeError):
            return default_max_freq
            
    def get_sweep_points_limits(self):
        """Get sweep points min and max from VNA device or use defaults."""
        default_min = 11
        default_max = 1001
        
        logging.info("[sweep_options_window.get_sweep_points_limits] Getting sweep points limits")
        
        if self.vna_device:
            device_type = type(self.vna_device).__name__
            logging.info(f"[sweep_options_window.get_sweep_points_limits] Checking device {device_type} for limits")
            
            try:
                # Try to get limits from the connected VNA device
                if hasattr(self.vna_device, 'sweep_points_min'):
                    sweep_min = getattr(self.vna_device, 'sweep_points_min', default_min)
                    logging.info(f"[sweep_options_window.get_sweep_points_limits] Device min found: {sweep_min}")
                else:
                    sweep_min = default_min
                    logging.warning(f"[sweep_options_window.get_sweep_points_limits] Device has no sweep_points_min, using default: {default_min}")
                    
                if hasattr(self.vna_device, 'sweep_points_max'):
                    sweep_max = getattr(self.vna_device, 'sweep_points_max', default_max)
                    logging.info(f"[sweep_options_window.get_sweep_points_limits] Device max found: {sweep_max}")
                else:
                    sweep_max = default_max
                    logging.warning(f"[sweep_options_window.get_sweep_points_limits] Device has no sweep_points_max, using default: {default_max}")
                
                # Check if device has valid_datapoints and use the maximum from there if available
                if hasattr(self.vna_device, 'valid_datapoints') and self.vna_device.valid_datapoints:
                    max_from_valid_datapoints = max(self.vna_device.valid_datapoints)
                    # Use the higher value between sweep_points_max and max(valid_datapoints)
                    if max_from_valid_datapoints > sweep_max:
                        sweep_max = max_from_valid_datapoints
                        logging.info(f"[sweep_options_window.get_sweep_points_limits] Using max from valid_datapoints: {sweep_max}")
                
                logging.info(f"[sweep_options_window.get_sweep_points_limits] Final device limits: {sweep_min} - {sweep_max}")
                return int(sweep_min), int(sweep_max)
            except (AttributeError, ValueError, TypeError) as e:
                logging.error(f"[sweep_options_window.get_sweep_points_limits] Error getting device limits: {e}")
        else:
            logging.warning("[sweep_options_window.get_sweep_points_limits] No VNA device available")
        
        # Fallback to defaults if no device or device doesn't have limits
        logging.info(f"[sweep_options_window.get_sweep_points_limits] Using default limits: {default_min} - {default_max}")
        return default_min, default_max

    def get_frequency_limits(self):
        """Get frequency limits from VNA device; return (None, None) if no device."""
        self._has_device_freq_limits = False

        if self.vna_device:
            device_type = type(self.vna_device).__name__
            try:
                min_freq_hz = getattr(self.vna_device, 'sweep_min_freq_hz', None)
                max_freq_hz = getattr(self.vna_device, 'sweep_max_freq_hz', None)

                if hasattr(self.vna_device, '_vna'):
                    real_device = self.vna_device._vna
                    min_freq_hz = min_freq_hz or getattr(real_device, 'sweep_min_freq_hz', None)
                    max_freq_hz = max_freq_hz or getattr(real_device, 'sweep_max_freq_hz', None)

                # Default min to 50 kHz when device doesn't expose it explicitly
                if min_freq_hz is None:
                    min_freq_hz = 50000

                if max_freq_hz is not None and max_freq_hz > 0:
                    self._has_device_freq_limits = True
                    logging.info(f"[sweep_options_window.get_frequency_limits] Device {device_type}: {min_freq_hz/1e6:.3f} - {max_freq_hz/1e6:.3f} MHz")
                    return int(min_freq_hz), int(max_freq_hz)
                else:
                    logging.warning(f"[sweep_options_window.get_frequency_limits] Device {device_type} has no max frequency attribute")
            except (AttributeError, ValueError, TypeError) as e:
                logging.error(f"[sweep_options_window.get_frequency_limits] Error: {e}")

        logging.warning("[sweep_options_window.get_frequency_limits] No device — free range")
        return None, None

    def update_spinbox_range(self, spinbox, unit):
        """Exact device limits when connected; free (1 Hz–1 THz) when no device."""
        mult = self.unit_multiplier(unit)
        if getattr(self, '_has_device_freq_limits', False) and self.freq_min_hz is not None:
            spinbox.setRange(self.freq_min_hz / mult, self.freq_max_hz / mult)
            min_str = f"{self.freq_min_hz/1e3:.0f} kHz" if self.freq_min_hz < 1e6 else f"{self.freq_min_hz/1e9:.4f} GHz"
            max_str = f"{self.freq_max_hz/1e9:.4f} GHz" if self.freq_max_hz >= 1e9 else f"{self.freq_max_hz/1e6:.0f} MHz"
            spinbox.setToolTip(f"Device range: {min_str} – {max_str}")
        else:
            spinbox.setRange(1 / mult, 1e12 / mult)
            spinbox.setToolTip("No device connected — any frequency accepted")

    def unit_multiplier(self, unit):
        return {"Hz": 1, "kHz": 1e3, "MHz": 1e6, "GHz": 1e9}[unit]

    def init_ui(self, parent):
        """Initialize the user interface."""
        self.setWindowTitle(self.sweep_opt_ui_window_title)
        self.setGeometry(200, 200, 400, 300)
        
        apply_window_icon(self)
        
        # Central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(15)
        
        # Frequency Configuration Group
        freq_group = QGroupBox(self.sweep_opt_ui_freq_group)
        freq_layout = QFormLayout(freq_group)
        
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

        # Start Frequency with unit selector
        start_freq_layout = QHBoxLayout()
        start_freq_layout.setSpacing(10)

        self.start_freq_edit = QDoubleSpinBox()
        self.start_freq_edit.setDecimals(4)
        self.start_freq_edit.valueChanged.connect(self.on_frequency_changed)

        self.start_freq_unit = QComboBox()
        self.start_freq_unit.addItems(["Hz", "kHz", "MHz", "GHz"])
        self.start_freq_unit.setCurrentText("kHz")
        self.start_freq_unit.setItemDelegate(CenterDelegate(self.start_freq_unit))
        self.start_freq_unit.currentTextChanged.connect(self.on_frequency_changed)
        self.start_freq_unit.currentTextChanged.connect(
            lambda unit: self.update_spinbox_range(self.start_freq_edit, unit)
        )
        self.update_spinbox_range(self.start_freq_edit, self.start_freq_unit.currentText())

        start_freq_layout.addWidget(_sb_container(self.start_freq_edit), 1)
        start_freq_layout.addWidget(self.start_freq_unit, 1)
        freq_layout.addRow(self.sweep_opt_ui_start_freq, start_freq_layout)

        # Stop Frequency with unit selector
        stop_freq_layout = QHBoxLayout()
        stop_freq_layout.setSpacing(10)

        self.stop_freq_edit = QDoubleSpinBox()
        self.stop_freq_edit.setDecimals(4)
        self.stop_freq_edit.valueChanged.connect(self.on_frequency_changed)

        self.stop_freq_unit = QComboBox()
        self.stop_freq_unit.addItems(["Hz", "kHz", "MHz", "GHz"])
        self.stop_freq_unit.setCurrentText("GHz")
        self.stop_freq_unit.setItemDelegate(CenterDelegate(self.stop_freq_unit))
        self.stop_freq_unit.currentTextChanged.connect(self.on_frequency_changed)
        self.stop_freq_unit.currentTextChanged.connect(
            lambda unit: self.update_spinbox_range(self.stop_freq_edit, unit)
        )
        self.update_spinbox_range(self.stop_freq_edit, self.stop_freq_unit.currentText())

        stop_freq_layout.addWidget(_sb_container(self.stop_freq_edit), 1)
        stop_freq_layout.addWidget(self.stop_freq_unit, 1)
        freq_layout.addRow(self.sweep_opt_ui_stop_freq, stop_freq_layout)
        
        # Steps with device limits
        steps_layout = QVBoxLayout()

        self.segments_spinbox = SmartDatapointsSpinBox()
        self.segments_spinbox.setRange(self.sweep_points_min, self.sweep_points_max)
        self.segments_spinbox.valueChanged.connect(self.on_segments_changed)
        self.segments_spinbox.setSuffix(" steps")

        # Configure the smart spinbox with device-specific valid datapoints
        if self.vna_device and hasattr(self.vna_device, 'valid_datapoints'):
            self.segments_spinbox.set_valid_datapoints(self.vna_device.valid_datapoints)
            logging.info(f"[sweep_options_window] Configured smart spinbox with device datapoints: {self.vna_device.valid_datapoints}")
        else:
            self.segments_spinbox.set_free_mode()
            logging.info("[sweep_options_window] No valid_datapoints from device — free mode enabled")

        steps_layout.addWidget(_sb_container(self.segments_spinbox))
        
        # Device info label
        device_info_label = QLabel()
        if self.vna_device and hasattr(self.vna_device, 'name'):
            device_name = getattr(self.vna_device, 'name', 'Unknown Device')
            device_info_label.setText(self.sweep_opt_ui_device_label.format(
                name=device_name, min=self.sweep_points_min, max=self.sweep_points_max))
        else:
            device_info_label.setText(self.sweep_opt_ui_no_device_label.format(
                min=self.sweep_points_min, max=self.sweep_points_max))
        device_info_label.setStyleSheet("QLabel { font-size: 10px; font-style: italic; }")
        steps_layout.addWidget(device_info_label)

        freq_layout.addRow(self.sweep_opt_ui_steps, steps_layout)
        
        main_layout.addWidget(freq_group)
        
        # Calculated Values Group
        calc_group = QGroupBox(self.sweep_opt_ui_calc_group)
        calc_layout = QFormLayout(calc_group)

        self.center_freq_label = QLabel("0.000 MHz")
        self.center_freq_label.setStyleSheet("QLabel { font-weight: bold; }")
        calc_layout.addRow(self.sweep_opt_ui_center_freq, self.center_freq_label)

        self.span_label = QLabel("0.000 MHz")
        self.span_label.setStyleSheet("QLabel { font-weight: bold; }")
        calc_layout.addRow(self.sweep_opt_ui_span, self.span_label)

        self.hz_step_label = QLabel("0.000 Hz")
        self.hz_step_label.setStyleSheet("QLabel { font-weight: bold; }")
        calc_layout.addRow(self.sweep_opt_ui_hz_step, self.hz_step_label)
        
        main_layout.addWidget(calc_group)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        apply_button = QPushButton(self.sweep_opt_ui_btn_apply)
        apply_button.clicked.connect(lambda: self.apply_settings(parent))

        cancel_button = QPushButton(self.sweep_opt_ui_btn_cancel)
        cancel_button.clicked.connect(self.cancel_changes)

        reset_button = QPushButton(self.sweep_opt_ui_btn_reset)
        reset_button.clicked.connect(self.reset_to_defaults)
        
        button_layout.addWidget(reset_button)
        button_layout.addStretch()
        button_layout.addWidget(cancel_button)
        button_layout.addWidget(apply_button)
        
        main_layout.addLayout(button_layout)
        
    def frequency_to_hz(self, value, unit):
        """Convert frequency value to Hz based on unit."""
        multipliers = {
            "Hz": 1,
            "kHz": 1e3,
            "MHz": 1e6,
            "GHz": 1e9
        }
        return value * multipliers.get(unit, 1e6)  # Default to MHz if unknown
        
    def hz_to_frequency(self, hz_value, target_unit):
        """Convert Hz value to target unit."""
        multipliers = {
            "Hz": 1,
            "kHz": 1e3,
            "MHz": 1e6,
            "GHz": 1e9
        }
        return hz_value / multipliers.get(target_unit, 1e6)  # Default to MHz if unknown
        
    def load_settings(self):
        """Load settings from config.ini file."""
        # Default values (50 kHz to 1.5 GHz)
        default_start_hz = 50e3  # 50 kHz
        default_stop_hz = 1.5e9  # 1.5 GHz
        default_segments = 100
        
        # Load from settings (stored in Hz)
        start_freq_val = self.settings.value("Frequency/StartFreqHz", default_start_hz)
        stop_freq_val = self.settings.value("Frequency/StopFreqHz", default_stop_hz)
        segments_val = self.settings.value("Frequency/Segments", default_segments)
        
        # Load units
        start_unit = self.settings.value("Frequency/StartUnit", "kHz")
        stop_unit = self.settings.value("Frequency/StopUnit", "GHz")
        
        logging.info(f"[sweep_options_window.load_settings] Raw values from config: "
                    f"StartFreqHz={start_freq_val}, StopFreqHz={stop_freq_val}, Segments={segments_val}")
        logging.info(f"[sweep_options_window.load_settings] Raw units from config: "
                    f"StartUnit={start_unit}, StopUnit={stop_unit}")
        
        try:
            start_freq_hz = float(str(start_freq_val)) if start_freq_val is not None else default_start_hz
            stop_freq_hz = float(str(stop_freq_val)) if stop_freq_val is not None else default_stop_hz
            segments = int(str(segments_val)) if segments_val is not None else default_segments
        except (ValueError, TypeError) as e:
            logging.error(f"[sweep_options_window.load_settings] Error parsing values: {e}")
            start_freq_hz = default_start_hz
            stop_freq_hz = default_stop_hz
            segments = default_segments
        
        # Set units first
        self.start_freq_unit.setCurrentText(str(start_unit))
        self.stop_freq_unit.setCurrentText(str(stop_unit))
        
        # Convert and set frequency values
        start_freq_display = self.hz_to_frequency(start_freq_hz, str(start_unit))
        stop_freq_display = self.hz_to_frequency(stop_freq_hz, str(stop_unit))
        
        self.start_freq_edit.setValue(start_freq_display)
        self.stop_freq_edit.setValue(stop_freq_display)
        self.segments_spinbox.setValue(segments)
        
        logging.info(f"[sweep_options_window.load_settings] Final values set in UI: "
                    f"StartFreq={start_freq_display} {start_unit}, "
                    f"StopFreq={stop_freq_display} {stop_unit}, "
                    f"Segments={segments}")
        
    def save_settings(self):

        # Load configuration for sweep settings and frequency range parameters
        settings = get_settings(
            "INI/dut_measurement/sweep_config/sweep_config.ini",
            "modules/dut_measurement/ui/sweep_window/sweep_config/sweep_config.ini", 
            Path(__file__).resolve()        
        )

        settings.sync()

        """Save current settings to config.ini file."""
        logging.info("[sweep_options_window.save_settings] Saving settings to config.ini")
        
        # Convert to Hz for storage
        start_freq_hz = self.frequency_to_hz(self.start_freq_edit.value(), self.start_freq_unit.currentText())
        stop_freq_hz = self.frequency_to_hz(self.stop_freq_edit.value(), self.stop_freq_unit.currentText())
        
        logging.info(f"[sweep_options_window.save_settings] sValues to save: "
                    f"StartFreqHz={start_freq_hz} ({start_freq_hz/1e6:.3f} MHz), "
                    f"StopFreqHz={stop_freq_hz} ({stop_freq_hz/1e6:.3f} MHz), "
                    f"Segments={self.segments_spinbox.value()}")
        
        # Save frequencies in Hz and units separately
        settings.setValue("Frequency/StartFreqHz", start_freq_hz)
        settings.setValue("Frequency/StopFreqHz", stop_freq_hz)
        settings.setValue("Frequency/Segments", self.segments_spinbox.value())
        
        # Save units
        settings.setValue("Frequency/StartUnit", self.start_freq_unit.currentText())
        settings.setValue("Frequency/StopUnit", self.stop_freq_unit.currentText())
        
        settings.sync()
        logging.info("[sweep_options_window.save_settings] Settings saved successfully")

        load_sweep_configuration(self)
        
    def calculate_derived_values(self):
        """Calculate and update center frequency, span, and Hz/step."""
        # Safety check: ensure segments_spinbox exists
        if not hasattr(self, 'segments_spinbox') or self.segments_spinbox is None:
            logging.warning("[sweep_options_window.calculate_derived_values] segments_spinbox not yet initialized, skipping calculation")
            return
            
        # Get frequencies in Hz
        start_freq_hz = self.frequency_to_hz(self.start_freq_edit.value(), self.start_freq_unit.currentText())
        stop_freq_hz = self.frequency_to_hz(self.stop_freq_edit.value(), self.stop_freq_unit.currentText())
        segments = self.segments_spinbox.value()
        
        # Validate frequency range
        if start_freq_hz >= stop_freq_hz:
            self.center_freq_label.setText("Invalid Range")
            self.span_label.setText("Invalid Range")
            self.hz_step_label.setText("Invalid Range")
            return
            
        # Calculate center frequency
        center_freq_hz = (start_freq_hz + stop_freq_hz) / 2
        
        # Format center frequency with appropriate units
        if center_freq_hz >= 1e9:
            self.center_freq_label.setText(f"{center_freq_hz/1e9:.3f} GHz")
        elif center_freq_hz >= 1e6:
            self.center_freq_label.setText(f"{center_freq_hz/1e6:.3f} MHz")
        elif center_freq_hz >= 1e3:
            self.center_freq_label.setText(f"{center_freq_hz/1e3:.3f} kHz")
        else:
            self.center_freq_label.setText(f"{center_freq_hz:.3f} Hz")
        
        # Calculate span
        span_hz = stop_freq_hz - start_freq_hz
        
        # Format span with appropriate units
        if span_hz >= 1e9:
            self.span_label.setText(f"{span_hz/1e9:.3f} GHz")
        elif span_hz >= 1e6:
            self.span_label.setText(f"{span_hz/1e6:.3f} MHz")
        elif span_hz >= 1e3:
            self.span_label.setText(f"{span_hz/1e3:.3f} kHz")
        else:
            self.span_label.setText(f"{span_hz:.3f} Hz")
        
        # Calculate Hz/step
        if segments > 1:
            hz_per_step = span_hz / (segments - 1)
            
            # Format Hz/step with appropriate units
            if hz_per_step >= 1e6:
                self.hz_step_label.setText(f"{hz_per_step/1e6:.3f} MHz")
            elif hz_per_step >= 1e3:
                self.hz_step_label.setText(f"{hz_per_step/1e3:.3f} kHz")
            else:
                self.hz_step_label.setText(f"{hz_per_step:.3f} Hz")
        else:
            self.hz_step_label.setText("0.000 Hz")
            
    def on_frequency_changed(self):
        """Handle frequency changes."""
        self.calculate_derived_values()
        
        # Skip auto-saving during initialization
        if getattr(self, '_loading_settings', False):
            return
            
        # Auto-save frequency changes so they are immediately available for sweep
        try:
            start_freq_hz = self.frequency_to_hz(self.start_freq_edit.value(), self.start_freq_unit.currentText())
            stop_freq_hz = self.frequency_to_hz(self.stop_freq_edit.value(), self.stop_freq_unit.currentText())
            
            self.settings.setValue("Frequency/StartFreqHz", start_freq_hz)
            self.settings.setValue("Frequency/StopFreqHz", stop_freq_hz)
            self.settings.setValue("Frequency/StartUnit", self.start_freq_unit.currentText())
            self.settings.setValue("Frequency/StopUnit", self.stop_freq_unit.currentText())
            self.settings.sync()
            
            logging.info(f"[sweep_options_window.on_frequency_changed] Auto-saved frequencies: {start_freq_hz/1e6:.3f} - {stop_freq_hz/1e6:.3f} MHz")
            
            load_sweep_configuration(self)
            
            # Update main window configuration if available
            if self.parent() and hasattr(self.parent(), 'load_sweep_configuration'):
                logging.info("[sweep_options_window.on_frequency_changed] Updating parent graphics_window configuration")
            else:
                logging.warning("[sweep_options_window.on_frequency_changed] Parent graphics_window not available for config update")
        except Exception as e:
            logging.warning(f"[sweep_options_window.on_frequency_changed] Error auto-saving: {e}")
        
    def on_segments_changed(self):
        """Handle segments changes."""
        self.calculate_derived_values()
        
        # Skip auto-saving during initialization
        if getattr(self, '_loading_settings', False):
            return
            
        # Auto-save segments changes so they are immediately available for sweep
        self.settings.setValue("Frequency/Segments", self.segments_spinbox.value())
        self.settings.sync()
        logging.info(f"[sweep_options_window.on_segments_changed] Auto-saved segments: {self.segments_spinbox.value()}")
        
        # Update main window configuration if available
        if self.parent() and hasattr(self.parent(), 'load_sweep_configuration'):
            logging.info("[sweep_options_window.on_segments_changed] Updating parent graphics_window configuration")
        else:
            logging.warning("[sweep_options_window.on_segments_changed] Parent graphics_window not available for config update")
        load_sweep_configuration(self)

    def apply_settings(self, parent = None):
        """Apply and save current settings."""
        # Get frequencies in Hz for validation
        start_freq_hz = self.frequency_to_hz(self.start_freq_edit.value(), self.start_freq_unit.currentText())
        stop_freq_hz = self.frequency_to_hz(self.stop_freq_edit.value(), self.stop_freq_unit.currentText())
        
        # Validate inputs
        if start_freq_hz >= stop_freq_hz:
            QMessageBox.warning(
                self,
                self.sweep_opt_ui_err_inv_range_title,
                self.sweep_opt_ui_err_inv_range_msg
            )
            return
            
            
        # Validate steps range according to device limits
        steps_value = self.segments_spinbox.value()
        if steps_value < self.sweep_points_min or steps_value > self.sweep_points_max:
            device_name = getattr(self.vna_device, 'name', 'Current device') if self.vna_device else 'Current device'
            QMessageBox.warning(
                self,
                self.sweep_opt_ui_err_inv_steps_title,
                self.sweep_opt_ui_err_inv_steps_msg.format(
                    min=self.sweep_points_min, max=self.sweep_points_max, device=device_name)
            )
            return
            
        # Save settings
        self.save_settings()

        load_sweep_configuration(self, parent)

        update_sweep_info_label(self, parent)

        # Close window without confirmation message
        self.close()
        
    def reset_to_defaults(self):
        """Reset all values to default settings."""
        logging.info("[sweep_options_window.reset_to_defaults] Reset to defaults requested")
        
        reply = QMessageBox.question(
            self,
            self.sweep_opt_ui_reset_title,
            self.sweep_opt_ui_reset_msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            logging.info("[sweep_options_window.reset_to_defaults] Resetting to default values")
            
            # Set default values (50 kHz to 1.5 GHz)
            self.start_freq_unit.setCurrentText("kHz")
            self.start_freq_edit.setValue(50.0)  # 50 kHz
            
            self.stop_freq_unit.setCurrentText("GHz")
            self.stop_freq_edit.setValue(1.5)  # 1.5 GHz
            
            self.segments_spinbox.setValue(101)
            
            # Recalculate derived values
            self.calculate_derived_values()
        else:
            logging.info("[sweep_options_window.reset_to_defaults] Reset to defaults cancelled")

    def store_original_values(self):
        """Store original values when window opens for cancel functionality."""
        self.original_values = {
            'start_freq': self.start_freq_edit.value(),
            'start_unit': self.start_freq_unit.currentText(),
            'stop_freq': self.stop_freq_edit.value(),
            'stop_unit': self.stop_freq_unit.currentText(),
            'segments': self.segments_spinbox.value()
        }

    def cancel_changes(self):
        """Cancel changes and restore original values."""
        if hasattr(self, 'original_values') and self.original_values:
            # Restore original values
            self.start_freq_edit.setValue(self.original_values['start_freq'])
            self.start_freq_unit.setCurrentText(self.original_values['start_unit'])
            self.stop_freq_edit.setValue(self.original_values['stop_freq'])
            self.stop_freq_unit.setCurrentText(self.original_values['stop_unit'])
            self.segments_spinbox.setValue(self.original_values['segments'])
            
            # Recalculate derived values with original settings
            self.calculate_derived_values()
        
        # Close window without saving
        self.close()

    def closeEvent(self, event):
        """Handle window closing event to ensure parent is updated."""
        # Ensure parent graphics_window is updated with final configuration
        if self.parent() and hasattr(self.parent(), 'load_sweep_configuration'):
            logging.info("[sweep_options_window.closeEvent] Final update to parent graphics_window configuration")
        load_sweep_configuration(self, parent = self.main_window)
        
        # Call parent closeEvent
        super().closeEvent(event)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    
    # Mock parent for testing
    class MockParent:
        def load_sweep_configuration(self):
            pass
    
    mock_parent = MockParent()
    window = SweepOptionsWindow(mock_parent)
    window.show()
    sys.exit(app.exec())
