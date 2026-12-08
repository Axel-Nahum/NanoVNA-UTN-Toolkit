from NanoVNA_UTN_Toolkit.utils import safe_import
import logging
import sys

from PySide6.QtWidgets import QToolTip

update_spinbox_range, unit_multiplier, update_sweep_config = safe_import("NanoVNA_UTN_Toolkit.modules.dut_measurement.ui.wizard_cal_windows.wizard_cal_utils.sweep_cal", "update_spinbox_range", "unit_multiplier", "update_sweep_config")

# ------------------------------------------------------------------------------------------------------------------ #

def get_frequency_limits(self):
    """Get frequency limits from VNA device or use defaults."""
    default_min_hz = 50000      # 50 kHz default minimum
    default_max_hz = 1500000000 # 1.5 GHz default maximum
    
    logging.info("[CalibrationWizard] Getting frequency limits")
    
    if self.vna_device:
        device_type = type(self.vna_device).__name__
        logging.info(f"[CalibrationWizard] Checking device {device_type} for frequency limits")
        
        try:
            # Check for device-specific frequency limits
            min_freq_hz = getattr(self.vna_device, 'sweep_min_freq_hz', None)
            max_freq_hz = getattr(self.vna_device, 'sweep_max_freq_hz', None)
            
            # Handle wrapped devices (like PatchedVNA)
            if hasattr(self.vna_device, '_vna'):
                real_device = self.vna_device._vna
                min_freq_hz = min_freq_hz or getattr(real_device, 'sweep_min_freq_hz', None)
                max_freq_hz = max_freq_hz or getattr(real_device, 'sweep_max_freq_hz', None)
            
            if min_freq_hz is not None and max_freq_hz is not None:
                logging.info(f"[CalibrationWizard] Device frequency limits: {min_freq_hz/1e6:.3f} - {max_freq_hz/1e6:.3f} MHz")
                return int(min_freq_hz), int(max_freq_hz)
            else:
                logging.warning(f"[CalibrationWizard] Device {device_type} has no frequency limit attributes")
                
        except (AttributeError, ValueError, TypeError) as e:
            logging.error(f"[CalibrationWizard] Error getting device frequency limits: {e}")
    else:
        logging.warning("[CalibrationWizard] No VNA device available")
    
    # Fallback to defaults if no device or device doesn't have limits
    logging.info(f"[CalibrationWizard] Using default frequency limits: {default_min_hz/1e6:.3f} - {default_max_hz/1e6:.3f} MHz")
    return default_min_hz, default_max_hz

def update_frequency_ranges(self):
    """Update frequency spinbox ranges based on device limits."""
    try:
        # Update start frequency range
        start_unit = self.start_freq_unit.currentText()
        update_spinbox_range(self, self.start_freq_input, start_unit)
        
        # Update stop frequency range
        stop_unit = self.stop_freq_unit.currentText()
        update_spinbox_range(self, self.stop_freq_input, stop_unit)
        
        logging.info(f"[CalibrationWizard] Updated frequency ranges for device limits: {self.freq_min_hz/1e6:.3f} - {self.freq_max_hz/1e6:.3f} MHz")
        
    except Exception as e:
        logging.error(f"[CalibrationWizard] Error updating frequency ranges: {e}")
        # Use default behavior on error
        pass

def on_frequency_changed_range(self):
    start_val_hz = self.start_freq_input.value() * unit_multiplier(self, self.start_freq_unit.currentText())
    stop_val_hz  = self.stop_freq_input.value()  * unit_multiplier(self, self.stop_freq_unit.currentText())

    # Use device limits if available, otherwise fallback to defaults
    # The spinbox range is already constrained to the device limits (or free if no device).
    # Just track the last valid values for use by other callers.
    self.last_start_value = self.start_freq_input.value()
    self.last_stop_value = self.stop_freq_input.value()

    update_sweep_config(self)