// Settings: tags per spool and Home Assistant sync

function applySettings(s) {
    if(!s) return;
    document.getElementById("tagsPerSpool").value = String(s.tags_per_spool || 2);
    document.getElementById("haEnabled").checked = !!s.ha_enabled;
    document.getElementById("haUrl").value = s.ha_url || "";
    document.getElementById("haEntity").value = s.ha_entity || "todo.filamente";
    document.getElementById("haBuyEntity").value = s.ha_buy_entity || "";
    showLabelSize(s.label_size || "40x30");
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
        "ha_entity": document.getElementById("haEntity").value.trim(),
        "ha_buy_entity": document.getElementById("haBuyEntity").value.trim()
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

function showLabelSize(size) {
    labelSize = size;
    const [w, h] = size.split("x");
    document.getElementById("labelWidth").value = w;
    document.getElementById("labelHeight").value = h;
    const preset = document.getElementById("labelPreset");
    preset.value = Array.from(preset.options).some((o) => o.value === size) ? size : "custom";
}

function saveLabelSize(size) {
    if(!/^\d{2,3}x\d{2,3}$/.test(size)) return;
    const [w, h] = size.split("x").map(Number);
    if(w < 15 || h < 15 || w > 150 || h > 150) return;
    showLabelSize(size);
    socket.emit("settings_save", {"label_size": size});
}

document.getElementById("labelPreset").addEventListener("change", (e) => {
    if(e.target.value === "custom") {
        document.getElementById("labelWidth").focus();
    } else {
        saveLabelSize(e.target.value);
    }
});

["labelWidth", "labelHeight"].forEach((id) => {
    document.getElementById(id).addEventListener("change", () => {
        saveLabelSize(parseInt(document.getElementById("labelWidth").value) + "x" +
            parseInt(document.getElementById("labelHeight").value));
    });
});

// ---------------------------------------------------------------- backup

function exportBackup() {
    socket.emit("backup_export");
}

document.getElementById("backupFile").addEventListener("change", (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if(!file) return;
    if(!confirm("Sicherung \u201e" + file.name + "\u201c wiederherstellen? Datenbank, Vorlagen und Einstellungen " +
        "werden dadurch ersetzt (der jetzige Stand wird vorher automatisch gesichert).")) return;
    const reader = new FileReader();
    reader.onload = () => socket.emit("backup_import", {"data": reader.result});
    reader.readAsText(file, "utf-8");
});

socket.on("backup", (backup) => {
    downloadTextFile(backup.filename, backup.data);
    showMessage("backupResult", true, "Sicherung gespeichert (" + backup.filename + ").");
});

socket.on("backup_imported", (result) => {
    showMessage("backupResult", result.ok, result.message + (result.ok ? " Die Seite wird neu geladen\u2026" : ""));
    if(result.ok) setTimeout(() => window.location.reload(), 1500);
});

// ---------------------------------------------------------------- update hint

function showUpdate(info) {
    if(!info) return;
    document.getElementById("updateVersion").textContent = info.version || "";
    document.getElementById("updateLink").href = info.url || "#";
    document.getElementById("updateBanner").style.setProperty("display", "flex", "important");
}

socket.on("update_available", (info) => {
    showUpdate(info);
});
