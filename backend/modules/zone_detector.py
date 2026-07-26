import cv2


class ZoneDetector:

    def __init__(self):

        self.locked_lane = None

        self.release_counter = 0

        self.release_after = 20

    def update(self, bbox, w, h):

        if bbox is None:

            self.release_counter += 1

            if self.release_counter >= self.release_after:
                self.locked_lane = None

            return self.locked_lane

        self.release_counter = 0

        if self.locked_lane is not None:
            return self.locked_lane

        x1, y1, x2, y2 = bbox

        cx = (x1+x2)//2
        cy = (y1+y2)//2

        mx = w//2
        my = h//2

        zone = 90

        left = mx-zone
        right = mx+zone
        top = my-zone
        bottom = my+zone

        if cy < top:
            self.locked_lane = "NORTH"

        elif cy > bottom:
            self.locked_lane = "SOUTH"

        elif cx < left:
            self.locked_lane = "WEST"

        elif cx > right:
            self.locked_lane = "EAST"

        return self.locked_lane

    def draw(self, frame):

        h, w = frame.shape[:2]

        mx = w//2
        my = h//2

        zone = 90

        cv2.line(frame,(mx,0),(mx,h),(0,255,255),2)
        cv2.line(frame,(0,my),(w,my),(0,255,255),2)

        cv2.rectangle(
            frame,
            (mx-zone,my-zone),
            (mx+zone,my+zone),
            (255,255,0),
            2
        )

        if self.locked_lane:

            cv2.putText(
                frame,
                f"LOCKED : {self.locked_lane}",
                (20,40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0,255,0),
                2
            )

        return frame