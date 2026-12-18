// ACE Pro view (slots, drying) with data from Home Assistant

function updatePrinter(data) {
    printerState = data || {"available": false};
    const section = document.getElementById("aceSection");
    const slots = printerState.slots || [];
    section.style.display = printerState.available && slots.length ? "" : "none";
    if(printerState.available && slots.length) {
        renderAceSlots(slots);
        renderDrying();
    }
    renderLibrary();
}

function renderAceSlots(slots) {
    const container = document.getElementById("aceSlots");
    container.innerHTML = "";
    const byId = new Map(library.map((e) => [e.id, e]));
    slots.forEach((slot) => {
        const col = document.createElement("div");
        col.className = "col-sm-6 col-lg-3";
        const card = document.createElement("div");
        card.className = "ace-slot border rounded-3 p-3 h-100 bg-body" +
            (slot.slot === printerState.loaded_slot ? " ace-slot-active" : "");
        const head = document.createElement("div");
        head.className = "d-flex align-items-center gap-2 mb-2";
        const swatch = document.createElement("span");
        swatch.className = "library-swatch";
        swatch.style.backgroundColor = slot.loaded ? (slot.color || "transparent") : "transparent";
        const label = document.createElement("span");
        label.className = "fw-semibold";
        label.textContent = "Fach " + slot.slot;
        head.append(swatch, label);
        if(slot.slot === printerState.loaded_slot) {
            const badge = document.createElement("span");
            badge.className = "badge text-bg-success ms-auto";
            badge.textContent = "aktiv";
            head.appendChild(badge);
        }
        card.appendChild(head);

        const body = document.createElement("div");
        body.className = "small";
        if(!slot.loaded) {
            body.textContent = "leer";
            body.classList.add("text-body-secondary");
        } else {
            const entry = slot.entry_id ? byId.get(slot.entry_id) : null;
            const name = document.createElement("div");
            name.className = "fw-semibold";
            name.textContent = entry ? entry.name : slot.type;
            const info = document.createElement("div");
            info.className = "text-body-secondary";
            if(entry) {
                const grams = remainingOf(entry);
                info.textContent = [entry.manufacturer, slot.type,
                    grams.length ? "Rest " + grams.map((g) => g + " g").join(" + ") : ""].filter(Boolean).join(" \u00b7 ");
            } else {
                info.textContent = "Nicht in der Datenbank (" + (slot.color || "") + ")";
            }
            body.append(name, info);
            if(entry && entry.dried_at) {
                const dried = document.createElement("div");
                dried.className = "text-body-secondary";
                dried.textContent = "Getrocknet " + formatDate(entry.dried_at);
                body.appendChild(dried);
            }
        }
        card.appendChild(body);
        col.appendChild(card);
        container.appendChild(col);
    });
    const info = [];
    if(printerState.humidity) info.push("Luftfeuchte " + printerState.humidity + " %");
    info.push("Daten aus Home Assistant, Stand " + new Date().toLocaleTimeString(undefined, {hour: "2-digit", minute: "2-digit"}));
    document.getElementById("aceInfo").textContent = info.join(" \u00b7 ");
}

var dryingDefaultsSet = false;

function renderDrying() {
    const box = document.getElementById("aceDrying");
    box.style.display = printerState.can_dry ? "" : "none";
    if(!printerState.can_dry) return;
    const s = printerState.suggestion || {"temp": 45, "minutes": 360};
    if(!dryingDefaultsSet) {
        document.getElementById("dryTemp").value = s.temp;
        document.getElementById("dryHours").value = s.minutes / 60;
        dryingDefaultsSet = true;
    }
    const types = Array.from(new Set((printerState.slots || []).filter((x) => x.loaded).map((x) => x.type)));
    document.getElementById("drySuggestion").textContent = "Vorschlag f\u00fcr " + (types.join(", ") || "den Inhalt") +
        ": " + s.temp + " \u00b0C (Richtwert; bei gemischtem Inhalt z\u00e4hlt das empfindlichste Filament).";
    const drying = printerState.drying || {};
    const status = document.getElementById("dryStatus");
    if(drying.active) {
        status.className = "small text-success";
        status.textContent = "Trocknet gerade" + (drying.remaining_min && drying.remaining_min !== "0" ?
            " \u00b7 noch " + drying.remaining_min + " min" : "");
    } else if(!status.dataset.message) {
        status.className = "small text-body-secondary";
        status.textContent = "Trocknung aus";
    }
    document.getElementById("dryStopBtn").disabled = !drying.active;
}

function startDrying() {
    const temp = parseInt(document.getElementById("dryTemp").value);
    const hours = parseFloat(String(document.getElementById("dryHours").value).replace(",", "."));
    if(isNaN(temp) || isNaN(hours)) return;
    if(!confirm("ACE-Trocknung mit " + temp + " \u00b0C f\u00fcr " + hours.toLocaleString() + " h starten?")) return;
    socket.emit("dry_start", {"temp": temp, "minutes": Math.round(hours * 60)});
    showDryMessage(null, "Starte Trocknung\u2026");
}

function stopDrying() {
    socket.emit("dry_stop");
    showDryMessage(null, "Stoppe Trocknung\u2026");
}

function showDryMessage(ok, text) {
    const status = document.getElementById("dryStatus");
    status.className = "small " + (ok === null ? "text-body-secondary" : ok ? "text-success" : "text-danger");
    status.textContent = text;
    status.dataset.message = "1";
    setTimeout(() => { delete status.dataset.message; }, 60000);
}

socket.on("printer", (data) => {
    updatePrinter(data);
});

socket.on("dry_result", (result) => {
    showDryMessage(result.ok, result.message);
    setTimeout(() => socket.emit("ha_sync_now"), 3000);
});
