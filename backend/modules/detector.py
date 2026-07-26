import ultralytics


class AmbulanceDetector:

    def __init__(self, model_path="ambulance_brain.pt", confidence=0.6):
        self.model = ultralytics.YOLO(model_path)
        self.confidence = confidence

    def detect(self, frame):
        return self.model(
            frame,
            conf=self.confidence,
            verbose=False
        )