// Filament library (list of all written / scanned filaments)

var library = [];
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
        entry.name, entry.note, d.type, entry.manufacturer, d.color,
        w + "g", w + " g", w >= 1000 ? (w / 1000) + "kg " + (w / 1000) + " kg" : "",
        d.range_a.nozzle_min + "\u00b0", d.range_a.nozzle_max + "\u00b0",
        d.range_a.nozzle_min + "-" + d.range_a.nozzle_max,
        d.bed_min + "\u00b0", d.bed_max + "\u00b0",
        entry.source === "scanned" ? "scanned gescannt eingelesen" : "written geschrieben",
        entry.stock > 0 ? "vorrätig da" : "leer aufgebraucht",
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
        sub.textContent = (entry.source === "scanned" ? "Eingelesen" : "Geschrieben") + " \u00b7 " + formatDate(entry.updated) +
            " \u00b7 " + entry.tag_count + (entry.tag_count === 1 ? " Tag" : " Tags") +
            (entry.note ? " \u00b7 " + entry.note : "");
        sub.title = "Zuletzt verwendet: " + formatDateTime(entry.updated);
        name.appendChild(sub);
        cell(row, name, "library-name");

        cell(row, entry.manufacturer || "\u2013");
        cell(row, d.type);
        const temps = document.createElement("div");
        temps.className = "small lh-sm";
        temps.innerHTML = "";
        const nozzle = document.createElement("div");
        nozzle.textContent = "D\u00fcse " + formatRange(d.range_a.nozzle_min, d.range_a.nozzle_max, "\u00b0C");
        const bed = document.createElement("div");
        bed.className = "text-body-secondary";
        bed.textContent = "Bett " + formatRange(d.bed_min, d.bed_max, "\u00b0C");
        temps.append(nozzle, bed);
        cell(row, temps);
        cell(row, formatWeight(d.weight));
        const stock = document.createElement("div");
        stock.className = "library-stock";
        const minus = button("\u2212", "btn-outline-secondary stock-btn", () => changeStock(entry, -1));
        minus.title = "Eine Spule weniger (z. B. aufgebraucht)";
        minus.disabled = entry.stock <= 0;
        const count = document.createElement("span");
        count.className = "stock-count";
        count.textContent = entry.stock > 0 ? String(entry.stock) : "leer";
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
        actions.appendChild(button("Ändern", "btn-outline-dark", () => editLibraryEntry(entry)));
        actions.appendChild(button("Löschen", "btn-outline-danger", () => deleteLibraryEntry(entry)));
        cell(row, actions, "text-end");
        body.appendChild(row);
    });
    document.getElementById("libraryEmpty").style.display = library.length ? "none" : "";
    const spools = library.reduce((sum, e) => sum + Math.max(0, e.stock), 0);
    const kinds = library.filter((e) => e.stock > 0).length;
    document.getElementById("libraryTotals").textContent = library.length ?
        spools + (spools === 1 ? " Spule" : " Spulen") + " von " + kinds + (kinds === 1 ? " Filament" : " Filamenten") +
        " vorrätig" : "";
    if(library.length && !entries.length) {
        const row = document.createElement("tr");
        const td = cell(row, "Kein Filament passt zu \u201e" + query + "\u201c.", "text-body-secondary");
        td.colSpan = 8;
        body.appendChild(row);
    }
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

function loadLibraryEntry(entry) {
    loadFilamentData(Object.assign({}, entry.data, {"manufacturer": entry.manufacturer}));
    window.scrollTo({top: 0, behavior: "smooth"});
}

function changeStock(entry, delta) {
    socket.emit("library_stock", {"id": entry.id, "delta": delta});
}

function writeLibraryEntry(entry) {
    // Put the entry into the form (so the form shows what is being written), then write
    loadFilamentData(Object.assign({}, entry.data, {"manufacturer": entry.manufacturer}));
    writeTag();
}

function editLibraryEntry(entry) {
    const name = prompt("Name für dieses Filament (z. B. \"Sunlu PETG Schwarz\"):", entry.name);
    if(name === null) return;
    const manufacturer = prompt("Hersteller:", entry.manufacturer || "");
    if(manufacturer === null) return;
    const note = prompt("Notiz (optional, z. B. Shop, Preis, Restmenge):", entry.note || "");
    if(note === null) return;
    socket.emit("library_update", {"id": entry.id, "name": name, "manufacturer": manufacturer, "note": note});
}

function deleteLibraryEntry(entry) {
    if(!confirm("\"" + entry.name + "\" aus der Datenbank entfernen? (Die Tags selbst bleiben unverändert.)")) return;
    socket.emit("library_delete", {"id": entry.id});
}

function csvValue(value) {
    const text = String(value === undefined || value === null ? "" : value);
    return /[";\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
}

function exportLibrary() {
    const header = ["Name", "Notiz", "Typ", "Hersteller", "Farbe", "Düse min", "Düse max", "Bett min", "Bett max", "Gewicht (g)", "Spulen", "Tags", "Tag-IDs", "Quelle", "Erstellt", "Zuletzt verwendet"];
    const lines = [header.join(";")];
    library.forEach((e) => {
        const d = e.data;
        lines.push([e.name, e.note, d.type, d.manufacturer, d.color, d.range_a.nozzle_min, d.range_a.nozzle_max,
            d.bed_min, d.bed_max, d.weight, e.stock, e.tag_count, e.uids.join(" "), e.source === "scanned" ? "eingelesen" : "geschrieben",
            formatDateTime(e.created), formatDateTime(e.updated)].map(csvValue).join(";"));
    });
    // BOM so that Excel opens umlauts correctly
    downloadTextFile("filament-datenbank.csv", "\ufeff" + lines.join("\r\n"));
}

librarySearch.addEventListener("input", renderLibrary);
(function() {
    const box = document.getElementById("hideEmpty");
    try { box.checked = localStorage.getItem("hideEmpty") === "1"; } catch(e) {}
    box.addEventListener("change", () => {
        try { localStorage.setItem("hideEmpty", box.checked ? "1" : "0"); } catch(e) {}
        renderLibrary();
    });
})();
librarySearch.addEventListener("keydown", (e) => { if(e.key === "Escape") { librarySearch.value = ""; renderLibrary(); } });
