class DecisionEngine:

    def __init__(self, confirmation_frames=3):
        self.confirmation_frames = confirmation_frames
        self.detect_counter = 0

    def update(self, ambulance_detected):
        """
        Returns True only after the ambulance
        has been detected for consecutive frames.
        """

        if ambulance_detected:
            self.detect_counter += 1
        else:
            self.detect_counter = 0

        return self.detect_counter >= self.confirmation_frames