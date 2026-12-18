// Filament library (list of all written / scanned filaments)

var library = [];
// Printer data from Home Assistant (set by printer.js): remaining weights and ACE slots
var printerState = {"available": false};
const librarySearch = document.getElementById("librarySearch");

function formatRange(min, max, unit) {
    if(!min && !max) return "\u2013";
    return (min === max ? min : min + "\u2013" + max) + " " + unit;
}

function formatWeight(weight) {
    return weight >= 1000 ? (weight / 1000).toLocaleString() + " kg" : weight + " g";
}

function formatDate(timestamp) {
    return new Date(timestamp * 1000).toLocaleDateString(undefined, {day: "2-digit", month: "2-digit", year: "2-digit"});
}

function formatDateTime(timestamp) {
    return new Date(timestamp * 1000).toLocaleString();
}

function formatMoney(value) {
    return value.toLocaleString(undefined, {style: "currency", currency: "EUR"});
}

function remainingOf(entry) {
    return (printerState.remaining || {})[String(entry.id)] || [];
}

function cell(row, content, className) {
    const td = document.createElement("td");
    if(className) td.className = className;
    if(content instanceof Node) td.appendChild(content); else td.textContent = content;
    row.appendChild(td);
    return td;
}

function button(text, style, onClick) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "btn btn-sm " + style + " ms-1";
    b.textContent = text;
    b.addEventListener("click", onClick);
    return b;
}

function searchText(entry) {
    const d = entry.data;
    const w = d.weight;
    return [
        entry.name, entry.note, d.type, entry.manufacturer, d.color, entry.location,
        w + "g", w + " g", w >= 1000 ? (w / 1000) + "kg " + (w / 1000) + " kg" : "",
        d.range_a.nozzle_min + "\u00b0", d.range_a.nozzle_max + "\u00b0",
        d.range_a.nozzle_min + "-" + d.range_a.nozzle_max,
        d.bed_min + "\u00b0", d.bed_max + "\u00b0",
        entry.source === "scanned" ? "scanned gescannt eingelesen" : "written geschrieben",
        entry.stock > 0 ? "vorrätig da" : "leer aufgebraucht",
        entry.min_stock > 0 && entry.stock < entry.min_stock ? "nachkaufen bestellen knapp" : "",
        entry.uids.join(" ")
    ].join(" ").toLowerCase();
}

function matchesSearch(entry, query) {
    if(!query) return true;
    const text = searchText(entry);
    // Every word must match; numbers also match temperatures ("230" finds 215-230 \u00b0C)
    return query.toLowerCase().split(/\s+/).every((word) => {
        const w = word.replace(/\u00b0c?$/, "");
        if(/^\d+$/.test(w) && entry.data.range_a.nozzle_min <= +w && +w <= entry.data.range_a.nozzle_max) return true;
        return text.includes(word) || text.includes(w);
    });
}

function renderLibrary() {
    const body = document.getElementById("libraryBody");
    body.innerHTML = "";
    const query = librarySearch.value.trim();
    const hideEmpty = document.getElementById("hideEmpty").checked;
    const entries = library.filter((e) => matchesSearch(e, query) && !(hideEmpty && e.stock <= 0));
    entries.forEach((entry) => {
        const d = entry.data;
        const row = document.createElement("tr");
        row.dataset.id = entry.id;
        if(entry.stock <= 0) row.classList.add("library-used-up");

        const swatch = document.createElement("span");
        swatch.className = "library-swatch";
        swatch.style.backgroundColor = d.color || "transparent";
        swatch.title = d.color || "keine Farbe";
        cell(row, swatch);

        const name = document.createElement("div");
        const title = document.createElement("div");
        title.className = "fw-semibold";
        title.textContent = entry.name;
        name.appendChild(title);
        const sub = document.createElement("div");
        sub.className = "small text-body-secondary";
        const subParts = [(entry.source === "scanned" ? "Eingelesen" : "Geschrieben") + " " + formatDate(entry.updated),
            entry.tag_count + (entry.tag_count === 1 ? " Tag" : " Tags")];
        if(entry.location) subParts.push("\ud83d\udccd " + entry.location);
        if(entry.note) subParts.push(entry.note);
        sub.textContent = subParts.join(" \u00b7 ");
        sub.title = "Zuletzt verwendet: " + formatDateTime(entry.updated) +
            (entry.dried_at ? "\nZuletzt getrocknet: " + formatDate(entry.dried_at) : "");
        if(entry.shop_url) {
            const link = document.createElement("a");
            link.href = entry.shop_url;
            link.target = "_blank";
            link.rel = "noopener";
            link.textContent = "Nachkaufen";
            link.className = "ms-1";
            sub.append(" \u00b7 ", link);
        }
        name.appendChild(sub);
        cell(row, name, "library-name");

        cell(row, entry.manufacturer || "\u2013");
        cell(row, d.type);
        const temps = document.createElement("div");
        temps.className = "small lh-sm";
        const nozzle = document.createElement("div");
        nozzle.textContent = "D\u00fcse " + formatRange(d.range_a.nozzle_min, d.range_a.nozzle_max, "\u00b0C");
        const bed = document.createElement("div");
        bed.className = "text-body-secondary";
        bed.textContent = "Bett " + formatRange(d.bed_min, d.bed_max, "\u00b0C");
        temps.append(nozzle, bed);
        cell(row, temps);
        cell(row, formatWeight(d.weight));

        const grams = remainingOf(entry);
        const rest = cell(row, grams.length ? grams.map((g) => g + " g").join(" + ") : "\u2013", "small");
        rest.title = grams.length ? "Restgewicht laut Anycubic Cloud" : "Keine passende Spule in der Anycubic Cloud";

        const stock = document.createElement("div");
        stock.className = "library-stock";
        const minus = button("\u2212", "btn-outline-secondary stock-btn", () => changeStock(entry, -1));
        minus.title = "Eine Spule weniger (z. B. aufgebraucht)";
        minus.disabled = entry.stock <= 0;
        const count = document.createElement("span");
        count.className = "stock-count";
        count.textContent = entry.stock > 0 ? String(entry.stock) : "leer";
        if(entry.min_stock > 0 && entry.stock < entry.min_stock) {
            count.classList.add("text-danger");
            count.title = "Unter dem Mindestbestand von " + entry.min_stock;
        }
        const plus = button("+", "btn-outline-secondary stock-btn", () => changeStock(entry, 1));
        plus.title = "Eine Spule mehr";
        stock.append(minus, count, plus);
        cell(row, stock, "text-center library-stock-cell");

        const actions = document.createElement("div");
        actions.className = "text-end";
        const write = button("Schreiben", "btn-success", () => writeLibraryEntry(entry));
        write.title = "Dieses Filament sofort auf einen Tag schreiben (Serienmodus gilt, falls angehakt)";
        actions.appendChild(write);
        actions.appendChild(button("Laden", "btn-outline-dark", () => loadLibraryEntry(entry)));
        actions.appendChild(button("\u00c4ndern", "btn-outline-dark", () => editLibraryEntry(entry)));
        cell(row, actions, "text-end");
        body.appendChild(row);
    });
    document.getElementById("libraryEmpty").style.display = library.length ? "none" : "";
    if(library.length && !entries.length) {
        const row = document.createElement("tr");
        const td = cell(row, "Kein Filament passt zu \u201e" + query + "\u201c.", "text-body-secondary");
        td.colSpan = 9;
        body.appendChild(row);
    }
    updateTotals();
}

function updateTotals() {
    const spools = library.reduce((sum, e) => sum + Math.max(0, e.stock), 0);
    const kinds = library.filter((e) => e.stock > 0).length;
    const value = library.reduce((sum, e) => sum + (e.price ? e.price * Math.max(0, e.stock) : 0), 0);
    const low = library.filter((e) => e.min_stock > 0 && e.stock < e.min_stock).length;
    const parts = [];
    if(library.length) {
        parts.push(spools + (spools === 1 ? " Spule" : " Spulen") + " von " + kinds +
            (kinds === 1 ? " Filament" : " Filamenten") + " vorr\u00e4tig");
        if(value > 0) parts.push("Wert ca. " + formatMoney(value));
        if(low) parts.push(low + " nachkaufen");
    }
    document.getElementById("libraryTotals").textContent = parts.join(" \u00b7 ");
}

// Suggestions for the manufacturer field: well-known brands plus everything in the library
const KNOWN_MANUFACTURERS = ["3DJake", "Anycubic", "Bambu Lab", "Creality", "Das Filament", "Elegoo", "Eryone", "eSun",
    "Extrudr", "Fiberlogy", "Geeetech", "Jayo", "Kingroon", "Overture", "Polymaker", "Prusament", "Sakata 3D",
    "Sunlu", "Tinmorry", "ZIRO"];

function updateManufacturerList() {
    const names = new Map();
    KNOWN_MANUFACTURERS.concat(library.map((e) => e.manufacturer)).forEach((m) => {
        if(m && !names.has(m.toLowerCase())) names.set(m.toLowerCase(), m);
    });
    const list = document.getElementById("manufacturerList");
    list.innerHTML = "";
    Array.from(names.values()).sort((a, b) => a.localeCompare(b, "de")).forEach((m) => {
        const option = document.createElement("option");
        option.value = m;
        list.appendChild(option);
    });
}

function updateLibrary(entries) {
    library = entries || [];
    renderLibrary();
    updateManufacturerList();
}

function highlightLibraryEntry(id) {
    if(!id) return;
    // Wait for the updated list to be rendered
    setTimeout(() => {
        const row = document.querySelector('#libraryBody tr[data-id="' + id + '"]');
        if(!row) return;
        row.classList.add("library-highlight");
        setTimeout(() => row.classList.remove("library-highlight"), 2500);
    }, 300);
}

function entryAsFormData(entry) {
    return Object.assign({}, entry.data, {"manufacturer": entry.manufacturer});
}

function loadLibraryEntry(entry) {
    loadFilamentData(entryAsFormData(entry));
    window.scrollTo({top: 0, behavior: "smooth"});
}

function changeStock(entry, delta) {
    socket.emit("library_stock", {"id": entry.id, "delta": delta});
}

function writeLibraryEntry(entry) {
    // Put the entry into the form (so the form shows what is being written), then write
    loadFilamentData(entryAsFormData(entry));
    writeTag();
}

// ---------------------------------------------------------------- edit dialog

var editedEntry = null;
var editModal = null;

function editLibraryEntry(entry) {
    editedEntry = entry;
    document.getElementById("editModalTitle").textContent = entry.name + " bearbeiten";
    document.getElementById("editName").value = entry.name;
    document.getElementById("editManufacturer").value = entry.manufacturer || "";
    document.getElementById("editStock").value = entry.stock;
    document.getElementById("editMinStock").value = entry.min_stock || 0;
    document.getElementById("editPrice").value = entry.price ? String(entry.price).replace(".", ",") : "";
    document.getElementById("editShopUrl").value = entry.shop_url || "";
    document.getElementById("editLocation").value = entry.location || "";
    document.getElementById("editNote").value = entry.note || "";
    const dried = document.getElementById("editDried");
    if(entry.dried_at) {
        const d = new Date(entry.dried_at * 1000);
        dried.value = d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" +
            String(d.getDate()).padStart(2, "0");
    } else {
        dried.value = "";
    }
    editModal = editModal || new bootstrap.Modal(document.getElementById("editModal"));
    editModal.show();
}

function saveEditedEntry() {
    if(!editedEntry) return;
    const name = document.getElementById("editName").value.trim();
    if(!name) {
        document.getElementById("editName").reportValidity();
        return;
    }
    const dried = document.getElementById("editDried").value;
    socket.emit("library_update", {
        "id": editedEntry.id,
        "name": name,
        "manufacturer": document.getElementById("editManufacturer").value,
        "note": document.getElementById("editNote").value,
        "location": document.getElementById("editLocation").value,
        "shop_url": document.getElementById("editShopUrl").value,
        "price": document.getElementById("editPrice").value,
        "min_stock": document.getElementById("editMinStock").value,
        "dried_at": dried ? new Date(dried + "T12:00:00").getTime() / 1000 : null
    });
    const stock = parseInt(document.getElementById("editStock").value);
    if(!isNaN(stock) && stock !== editedEntry.stock) {
        socket.emit("library_stock", {"id": editedEntry.id, "value": stock});
    }
    editModal.hide();
}

function deleteEditedEntry() {
    if(!editedEntry) return;
    if(!confirm("\"" + editedEntry.name + "\" aus der Datenbank entfernen? (Die Tags selbst bleiben unver\u00e4ndert.)")) return;
    socket.emit("library_delete", {"id": editedEntry.id});
    editModal.hide();
}

// ---------------------------------------------------------------- label

var labelSize = "40x30";

// Rough German colour names (thermal printers print black only, so the colour is also written as a word)
const COLOR_NAMES = [
    ["Schwarz", [25, 25, 25]], ["Weiß", [245, 245, 245]], ["Grau", [128, 128, 128]], ["Hellgrau", [190, 190, 190]],
    ["Silber", [170, 170, 175]], ["Rot", [210, 30, 30]], ["Dunkelrot", [130, 20, 30]], ["Orange", [245, 130, 20]],
    ["Gelb", [245, 215, 30]], ["Gold", [200, 160, 60]], ["Beige", [215, 190, 150]], ["Braun", [120, 75, 40]],
    ["Grün", [40, 160, 60]], ["Dunkelgrün", [20, 80, 40]], ["Hellgrün", [140, 215, 90]], ["Türkis", [30, 190, 180]],
    ["Hellblau", [120, 180, 235]], ["Blau", [40, 80, 190]], ["Dunkelblau", [20, 35, 100]], ["Lila", [120, 60, 170]],
    ["Violett", [160, 100, 210]], ["Pink", [240, 90, 160]], ["Rosa", [245, 180, 200]], ["Magenta", [200, 30, 140]]
];

function colorName(hex) {
    const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex || "");
    if(!m) return "";
    const rgb = [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)];
    let best = "", bestDist = Infinity;
    COLOR_NAMES.forEach(([name, c]) => {
        const dist = 2 * (rgb[0] - c[0]) ** 2 + 4 * (rgb[1] - c[1]) ** 2 + 3 * (rgb[2] - c[2]) ** 2;
        if(dist < bestDist) { bestDist = dist; best = name; }
    });
    return best;
}

function printEditedLabel() {
    if(editedEntry) printLabel(editedEntry);
}

function labelLines(entry) {
    const d = entry.data;
    const cname = colorName(d.color);
    return [
        [entry.manufacturer, d.type].filter(Boolean).join(" \u00b7 "),
        [cname, formatWeight(d.weight)].filter(Boolean).join(" \u00b7 "),
        "D\u00fcse " + formatRange(d.range_a.nozzle_min, d.range_a.nozzle_max, "\u00b0C"),
        "Bett " + formatRange(d.bed_min, d.bed_max, "\u00b0C"),
        entry.location ? "Ort: " + entry.location : "",
        entry.dried_at ? "Getrocknet " + formatDate(entry.dried_at) : ""
    ].filter(Boolean);
}

function printLabel(entry) {
    renderLabel(entry.name, entry.data.color, labelLines(entry));
}

function printTestLabel() {
    renderLabel("Testetikett " + labelSize.replace("x", " \u00d7 ") + " mm", "#000000",
        ["Hersteller \u00b7 PLA+", "Schwarz \u00b7 1 kg", "D\u00fcse 190\u2013230 \u00b0C", "Bett 50\u201360 \u00b0C"]);
}

function renderLabel(title, color, lines) {
    const [w, h] = labelSize.split("x").map(Number);
    const area = document.getElementById("labelPrint");
    area.innerHTML = "";
    const label = document.createElement("div");
    label.className = "label";
    label.style.width = w + "mm";
    label.style.height = h + "mm";
    const swatch = document.createElement("div");
    swatch.className = "label-color";
    swatch.style.backgroundColor = color || "#ffffff";
    swatch.style.width = Math.min(w * 0.12, 8) + "mm";
    const text = document.createElement("div");
    text.className = "label-text";
    const titleEl = document.createElement("div");
    titleEl.className = "label-title";
    titleEl.textContent = title;
    text.appendChild(titleEl);
    lines.forEach((line) => {
        const el = document.createElement("div");
        el.textContent = line;
        text.appendChild(el);
    });
    label.append(swatch, text);
    area.appendChild(label);

    // Make the text as big as possible while everything still fits (measured off-screen)
    area.style.cssText = "display:block; position:fixed; left:-3000px; top:0;";
    const fits = () => text.scrollHeight <= text.clientHeight + 0.5 &&
        Array.from(text.children).every((el) => el.scrollWidth <= el.clientWidth + 0.5);
    let size = h * 0.2;  // mm
    for(let i = 0; i < 60; i++) {
        text.style.fontSize = size + "mm";
        titleEl.style.fontSize = (size * 1.3) + "mm";
        if(fits() || size < 1.2) break;
        size *= 0.94;
    }
    area.style.cssText = "";
    document.getElementById("labelPageStyle").textContent =
        "@media print { @page { size: " + w + "mm " + h + "mm; margin: 0; } }";
    setTimeout(() => window.print(), 50);
}

// ---------------------------------------------------------------- CSV

function csvValue(value) {
    const text = String(value === undefined || value === null ? "" : value);
    return /[";\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
}

function exportLibrary() {
    const header = ["Name", "Notiz", "Typ", "Hersteller", "Farbe", "Düse min", "Düse max", "Bett min", "Bett max",
        "Gewicht (g)", "Spulen", "Mindestbestand", "Rest laut Drucker (g)", "Preis (€)", "Lagerort", "Shop-Link",
        "Zuletzt getrocknet", "Tags", "Tag-IDs", "Quelle", "Erstellt", "Zuletzt verwendet"];
    const lines = [header.join(";")];
    library.forEach((e) => {
        const d = e.data;
        lines.push([e.name, e.note, d.type, e.manufacturer, d.color, d.range_a.nozzle_min, d.range_a.nozzle_max,
            d.bed_min, d.bed_max, d.weight, e.stock, e.min_stock, remainingOf(e).join(" + "),
            e.price ? String(e.price).replace(".", ",") : "", e.location, e.shop_url,
            e.dried_at ? formatDate(e.dried_at) : "", e.tag_count, e.uids.join(" "),
            e.source === "scanned" ? "eingelesen" : "geschrieben",
            formatDateTime(e.created), formatDateTime(e.updated)].map(csvValue).join(";"));
    });
    // BOM so that Excel opens umlauts correctly
    downloadTextFile("filament-datenbank.csv", "\ufeff" + lines.join("\r\n"));
}

librarySearch.addEventListener("input", renderLibrary);
librarySearch.addEventListener("keydown", (e) => { if(e.key === "Escape") { librarySearch.value = ""; renderLibrary(); } });
(function() {
    const box = document.getElementById("hideEmpty");
    try { box.checked = localStorage.getItem("hideEmpty") === "1"; } catch(e) {}
    box.addEventListener("change", () => {
        try { localStorage.setItem("hideEmpty", box.checked ? "1" : "0"); } catch(e) {}
        renderLibrary();
    });
})();
