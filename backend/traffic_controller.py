import time

INTERSECTION_ZONE = {
    "x1": 0.35, "x2": 0.65,
    "y1": 0.35, "y2": 0.65,
}

NORMAL_CYCLE = [
    ["NORTH", "SOUTH"],
    ["EAST",  "WEST"],
]


class TrafficController:
    def __init__(self):
        self.mode = "NORMAL"

        self.signals = {
            "NORTH": "RED",
            "SOUTH": "RED",
            "EAST":  "RED",
            "WEST":  "RED",
        }

        # Timings
        self.green_time   = 25
        self.yellow_time  = 4
        self.all_red_time = 3

        # Emergency handling timings
        self.all_red_clearing_time = 3
        self.resume_clear_time     = 3

        self.cycle_phase = 0
        self.last_switch = time.time()
        self.phase_start = time.time()

        self.emergency_lane = None
        self.ambulance_missing = 0

        self.intersection_clear = True
        self.buzzer_active = False

        self._apply_normal_phase()

    # ---------------------------------------
    def _set_all_red(self):
        for lane in self.signals:
            self.signals[lane] = "RED"
    def _set_emergency_green(self):
        """Give GREEN only to the detected ambulance lane.
        Keep all other lanes RED."""

        self._set_all_red()

        if self.emergency_lane in self.signals:
            self.signals[self.emergency_lane] = "GREEN"

    def _apply_normal_phase(self):
        self._set_all_red()
        for lane in NORMAL_CYCLE[self.cycle_phase]:
            self.signals[lane] = "GREEN"

    def _apply_yellow_phase(self):
        self._set_all_red()
        for lane in NORMAL_CYCLE[self.cycle_phase]:
            self.signals[lane] = "YELLOW"

    # ---------------------------------------
    def update_normal_cycle(self):
        elapsed = time.time() - self.last_switch

        if elapsed < self.green_time:
            self._apply_normal_phase()

        elif elapsed < self.green_time + self.yellow_time:
            self._apply_yellow_phase()

        elif elapsed < self.green_time + self.yellow_time + self.all_red_time:
            self._set_all_red()

        else:
            self.cycle_phase = 1 - self.cycle_phase
            self.last_switch = time.time()
            self._apply_normal_phase()

    # ---------------------------------------
    def trigger_emergency(self, lane):
        if self.mode != "NORMAL":
            return

        self.emergency_lane = lane
        self.mode = "ALL_RED_CLEARING"
        self.phase_start = time.time()

        self._set_all_red()
        self.buzzer_active = True

    # ---------------------------------------
    def update_all_red_clearing(self):
        self._set_all_red()
        if time.time() - self.phase_start >= self.all_red_clearing_time:
            self.mode = "INTERSECTION_CHECK"
            self.phase_start = time.time()
            self.buzzer_active = False

    # ---------------------------------------
    def update_intersection_check(self):
        self._set_all_red()
        if self.intersection_clear:
            self.mode = "AMBULANCE_GREEN"
            self.phase_start = time.time()
            self.ambulance_missing = 0

    # ---------------------------------------
    def update_ambulance_green(self, ambulance_detected):
        self._set_emergency_green()

        if not ambulance_detected:
            self.ambulance_missing += 1
            if self.ambulance_missing >= 8:
                self.mode = "AMBULANCE_EXIT"
                self.phase_start = time.time()
        else:
            self.ambulance_missing = 0

    # ---------------------------------------
    def update_ambulance_exit(self, ambulance_detected):
        self._set_emergency_green()

        if ambulance_detected:
            self.mode = "AMBULANCE_GREEN"
            self.ambulance_missing = 0
            return

        if time.time() - self.phase_start >= 2:
            self.mode = "RESUME_CLEAR"
            self.phase_start = time.time()

    # ---------------------------------------
    def update_resume_clear(self):
        self._set_all_red()
        self.buzzer_active = True

        if time.time() - self.phase_start >= self.resume_clear_time:
            self.buzzer_active = False
            self._reset_normal()

    def _reset_normal(self):
        self.mode = "NORMAL"
        self.emergency_lane = None
        self.ambulance_missing = 0
        self.cycle_phase = 0
        self.last_switch = time.time()
        self._apply_normal_phase()

    # ---------------------------------------
    def update(self, ambulance_detected, ambulance_lane, intersection_clear):
        self.intersection_clear = intersection_clear

        if self.mode == "NORMAL":
            if ambulance_detected and ambulance_lane:
                self.trigger_emergency(ambulance_lane)
            else:
                self.update_normal_cycle()

        elif self.mode == "ALL_RED_CLEARING":
            self.update_all_red_clearing()

        elif self.mode == "INTERSECTION_CHECK":
            self.update_intersection_check()

        elif self.mode == "AMBULANCE_GREEN":
            self.update_ambulance_green(ambulance_detected)

        elif self.mode == "AMBULANCE_EXIT":
            self.update_ambulance_exit(ambulance_detected)

        elif self.mode == "RESUME_CLEAR":
            self.update_resume_clear()

    # ---------------------------------------
    def get_status(self):
        return {
            "mode": self.mode,
            "signals": self.signals,
            "emergency_lane": self.emergency_lane,
            "buzzer": self.buzzer_active,
        }