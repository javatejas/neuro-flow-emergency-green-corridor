from modules.traffic_state import TrafficState


class SignalManager:

    def __init__(self):
        self.state = TrafficState.NORMAL

    def set_state(self, state):
        self.state = state

    def get_state(self):
        return self.state