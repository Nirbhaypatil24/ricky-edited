#!/usr/bin/env python3
"""
Ricky Smart Autometer System
Main entry point for the application
"""

import sys
import os
import signal
import platform

# ---------------- DISPLAY SETUP ---------------- #

def setup_display():
    system = platform.system().lower()

    if system == "windows":
        os.environ["QT_QPA_PLATFORM"] = "windows"
    elif system == "linux":
        if "SSH_CONNECTION" in os.environ and "DISPLAY" not in os.environ:
            os.environ["DISPLAY"] = ":10.0"
        elif "DISPLAY" not in os.environ:
            os.environ["DISPLAY"] = ":0"
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    else:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"

setup_display()

# ---------------- QT ---------------- #

from PyQt5.QtWidgets import QApplication

# Add project root
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# ---------------- IMPORTS ---------------- #

from frontend.ui_manager import RickyUI
from backend.gpio_manager import GPIOManager
from backend.gps_manager import GPSManager
from backend.fare_calculator import FareCalculator
from backend.fare_sync_service import FareSyncService
from backend.mode_controller import ModeController
from backend.sos_system import SOSSystem
from backend.sos_sync_service import SosSyncService   # ✅ REQUIRED


# ---------------- MAIN APP ---------------- #

class RickyAutometer:
    def __init__(self):
        try:
            self.app = QApplication(sys.argv)
            self.app.setApplicationName("Ricky Autometer")
            print("✅ Qt Application created")
        except Exception as e:
            print(f"⚠️ Qt fallback: {e}")
            os.environ["QT_QPA_PLATFORM"] = "offscreen"
            self.app = QApplication(sys.argv)

        # -------- BACKEND SYSTEMS -------- #

        self.gpio_manager = GPIOManager()

        is_windows = sys.platform.startswith("win")

        self.gps_manager = GPSManager(
            force_simulation=is_windows
        )

        self.fare_calculator = FareCalculator(self.gps_manager)

        # ---- FARE SYNC (ADMIN → DEVICE) ----
        self.fare_sync = FareSyncService(
            base_url="https://ec2-13-220-53-209.compute-1.amazonaws.com",
            driver_id="DRIVER-00199",
            poll_interval_sec=15
        )
        self.fare_sync.attach(self.fare_calculator)

        # ---- SOS SYSTEM ----
        self.sos_system = SOSSystem(
           self.gpio_manager,
           gps_manager=self.gps_manager
         )

        # ✅ THIS WAS MISSING — CRITICAL
        self.sos_sync = SosSyncService(
            base_url="https://ec2-13-220-53-209.compute-1.amazonaws.com/api/sos"
        )
        self.sos_sync.attach(self.sos_system)

        self.mode_controller = ModeController(self.gpio_manager)

        # -------- UI -------- #

        self.ui = RickyUI(
            fare_calculator=self.fare_calculator,
            mode_controller=self.mode_controller,
            sos_system=self.sos_system
        )

        self.setup_connections()
        signal.signal(signal.SIGINT, self.signal_handler)

        print("🚗 Ricky Autometer System Initialized")

    # ---------------- SIGNALS ---------------- #

    def setup_connections(self):
        self.mode_controller.mode_changed.connect(self.ui.update_mode)

        self.gpio_manager.passenger_changed.connect(self.ui.update_passenger)
        self.gpio_manager.passenger_changed.connect(
            self.fare_calculator.handle_passenger_change
        )

        self.sos_system.sos_status_changed.connect(self.ui.update_sos_status)
        self.fare_calculator.fare_updated.connect(self.ui.update_fares)

        print("✅ Signal wiring complete")

    # ---------------- RUN ---------------- #

    def run(self):
        try:
            self.gpio_manager.start()
            self.gps_manager.start()
            self.fare_calculator.start()
            self.mode_controller.start()
            self.sos_system.start()

            self.ui.showFullScreen()
            print("🚀 Ricky Autometer running")
            return self.app.exec_()

        except Exception as e:
            print(f"❌ Startup error: {e}")
            return 1

    # ---------------- SHUTDOWN ---------------- #

    def signal_handler(self, *_):
        print("\n🛑 Shutdown requested")
        self.shutdown()
        sys.exit(0)

    def shutdown(self):
        try:
            self.fare_calculator.stop()
            self.gps_manager.stop()
            self.sos_system.stop()
            self.mode_controller.stop()
            self.gpio_manager.cleanup()
            print("🧹 Clean shutdown complete")
        except Exception as e:
            print(f"⚠️ Shutdown warning: {e}")


# ---------------- ENTRY ---------------- #

def main():
    print("=" * 50)
    print("🚗 RICKY SMART AUTOMETER SYSTEM")
    print("=" * 50)

    app = RickyAutometer()
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
