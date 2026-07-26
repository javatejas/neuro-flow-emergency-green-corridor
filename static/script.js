const MODE_DESCRIPTIONS = {
  "NORMAL":              "Normal traffic cycle running",
  "ALL_RED_CLEARING":    "EMERGENCY: All lanes stopped — clearing intersection",
  "INTERSECTION_CHECK":  "EMERGENCY: Verifying intersection is empty...",
  "AMBULANCE_GREEN":     "EMERGENCY: Ambulance corridor active",
  "AMBULANCE_EXIT":      "EMERGENCY: Ambulance exiting — holding corridor",
  "RESUME_CLEAR":        "EMERGENCY: Resuming normal cycle safely",
};

function applySignal(laneNum, signal) {
  const s = signal ? signal.toUpperCase() : "RED";
  document.getElementById(`lane${laneNum}_red`).classList.toggle("active",    s === "RED");
  document.getElementById(`lane${laneNum}_yellow`).classList.toggle("active", s === "YELLOW");
  document.getElementById(`lane${laneNum}_green`).classList.toggle("active",  s === "GREEN");
}

function updateStatus(data) {
  // Ambulance
  const ambEl = document.getElementById("ambulance");
  ambEl.textContent = data.ambulance ? "YES 🚑" : "NO";
  ambEl.className = data.ambulance ? "alert-yes" : "";

  // Lane
  document.getElementById("lane").textContent = data.lane || "None";

  // Mode
  const modeEl = document.getElementById("mode");
  modeEl.textContent = data.mode;
  modeEl.className = "mode-" + (data.mode || "NORMAL").toLowerCase().replace(/_/g, "-");

  // Mode banner
  const banner = document.getElementById("mode_banner");
  banner.textContent = MODE_DESCRIPTIONS[data.mode] || data.mode;
  banner.className = "mode-banner " + (
    data.mode === "NORMAL" ? "banner-normal" :
    data.mode === "AMBULANCE_GREEN" ? "banner-green" :
    "banner-emergency"
  );

  // Intersection zone
  const zoneEl = document.getElementById("intersection_clear");
  const clear = data.intersection_clear !== false;
  zoneEl.textContent = clear ? "CLEAR" : "BLOCKED";
  zoneEl.className = clear ? "status-clear" : "status-blocked";

  // Buzzer
  const buzzerEl = document.getElementById("buzzer");
  buzzerEl.textContent = data.buzzer ? "ACTIVE" : "OFF";
  buzzerEl.className = data.buzzer ? "alert-yes" : "";

  // Signal text cards
  document.getElementById("lane1_signal").textContent = data.lane1_signal || "RED";
  document.getElementById("lane2_signal").textContent = data.lane2_signal || "RED";

  // Traffic lights
  applySignal(1, data.lane1_signal);
  applySignal(2, data.lane2_signal);
}

async function fetchStatus() {
  try {
    const res = await fetch("/status");
    const data = await res.json();
    updateStatus(data);
  } catch (e) {
    console.error("Status fetch error:", e);
  }
}

// Poll every 500ms
setInterval(fetchStatus, 500);
fetchStatus();