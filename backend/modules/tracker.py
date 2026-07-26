import math
import time


class AmbulanceTracker:

    def __init__(self):
        self.track_id = 1
        self.center = None
        self.last_seen = 0

        self.timeout = 2
        self.max_distance = 100

    def _distance(self, p1, p2):
        return math.sqrt(
            (p1[0]-p2[0])**2 +
            (p1[1]-p2[1])**2
        )

    def update(self, bbox):

        if bbox is None:

            if time.time() - self.last_seen > self.timeout:
                self.center = None
                return None, False

            return self.track_id, True

        x1, y1, x2, y2 = bbox

        cx = (x1+x2)//2
        cy = (y1+y2)//2

        new_center = (cx, cy)

        if self.center is None:
            self.center = new_center
            self.last_seen = time.time()
            return self.track_id, True

        if self._distance(self.center, new_center) > self.max_distance:
            self.track_id += 1

        self.center = new_center
        self.last_seen = time.time()

        return self.track_id, True