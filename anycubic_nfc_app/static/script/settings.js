// Settings: tags per spool and Home Assistant sync

function applySettings(s) {
    if(!s) return;
    document.getElementById("tagsPerSpool").value = String(s.tags_per_spool || 2);
    document.getElementById("haEnabled").checked = !!s.ha_enabled;
    document.getElementById("haUrl").value = s.ha_url || "";
    document.getElementById("haEntity").value = s.ha_entity || "todo.filamente";
    const token = document.getElementById("haToken");
    token.value = "";
    token.placeholder = s.ha_has_token ? "gespeichert \u2013 leer lassen, um ihn zu behalten" : "Token hier einfügen";
}

function settingsFromForm() {
    return {
        "tags_per_spool": document.getElementById("tagsPerSpool").value,
        "ha_enabled": document.getElementById("haEnabled").checked,
        "ha_url": document.getElementById("haUrl").value.trim(),
        "ha_token": document.getElementById("haToken").value.trim(),
        "ha_entity": document.getElementById("haEntity").value.trim()
    };
}

function showMessage(id, ok, text) {
    const el = document.getElementById(id);
    el.className = "mt-3 small " + (ok === null ? "text-body-secondary" : ok ? "text-success" : "text-danger");
    el.textContent = text;
}

function saveSettings() {
    socket.emit("settings_save", settingsFromForm());
    showMessage("haTestResult", true, "Gespeichert.");
}

function testHA() {
    showMessage("haTestResult", null, "Teste Verbindung\u2026");
    socket.emit("ha_test", settingsFromForm());
}

function showHAStatus(status) {
    if(!status) return;
    const el = document.getElementById("haStatus");
    const time = status.time ? " (" + new Date(status.time * 1000).toLocaleTimeString(undefined,
        {hour: "2-digit", minute: "2-digit"}) + ")" : "";
    el.className = "mt-2 small " + (status.state === "ok" ? "text-success" :
        status.state === "error" ? "text-danger" : "text-body-secondary");
    el.textContent = (status.state === "ok" ? "\u2713 " : status.state === "error" ? "\u26a0 " : "") +
        status.message + time;
}

// The tags-per-spool choice is saved right away
document.getElementById("tagsPerSpool").addEventListener("change", () => {
    socket.emit("settings_save", {"tags_per_spool": document.getElementById("tagsPerSpool").value});
});
