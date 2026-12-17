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

function matchesSearch(entry, query) {
    if(!query) return true;
    const d = entry.data;
    const text = [entry.name, entry.note, d.type, d.manufacturer, d.color].join(" ").toLowerCase();
    return query.toLowerCase().split(/\s+/).every((word) => text.includes(word));
}

function renderLibrary() {
    const body = document.getElementById("libraryBody");
    body.innerHTML = "";
    const query = librarySearch.value.trim();
    const entries = library.filter((e) => matchesSearch(e, query));
    entries.forEach((entry) => {
        const d = entry.data;
        const row = document.createElement("tr");
        row.dataset.id = entry.id;

        const swatch = document.createElement("span");
        swatch.className = "library-swatch";
        swatch.style.backgroundColor = d.color || "transparent";
        swatch.title = d.color || "no color";
        cell(row, swatch);

        const name = document.createElement("div");
        const title = document.createElement("div");
        title.className = "fw-semibold";
        title.textContent = entry.name;
        name.appendChild(title);
        const sub = document.createElement("div");
        sub.className = "small text-body-secondary";
        sub.textContent = (entry.source === "scanned" ? "Scanned" : "Written") + (entry.note ? " \u00b7 " + entry.note : "");
        name.appendChild(sub);
        cell(row, name, "library-name");

        cell(row, d.type);
        cell(row, formatRange(d.range_a.nozzle_min, d.range_a.nozzle_max, "\u00b0C"));
        cell(row, formatRange(d.bed_min, d.bed_max, "\u00b0C"));
        cell(row, formatWeight(d.weight));
        cell(row, String(entry.tag_count));
        cell(row, formatDate(entry.updated)).title = formatDateTime(entry.updated);

        const actions = document.createElement("div");
        actions.className = "text-end";
        actions.appendChild(button("Load", "btn-dark", () => loadLibraryEntry(entry)));
        actions.appendChild(button("Edit", "btn-outline-dark", () => editLibraryEntry(entry)));
        actions.appendChild(button("Delete", "btn-outline-danger", () => deleteLibraryEntry(entry)));
        cell(row, actions, "text-end");
        body.appendChild(row);
    });
    document.getElementById("libraryEmpty").style.display = library.length ? "none" : "";
    if(library.length && !entries.length) {
        const row = document.createElement("tr");
        const td = cell(row, "No entry matches your search.", "text-body-secondary");
        td.colSpan = 9;
        body.appendChild(row);
    }
}

function updateLibrary(entries) {
    library = entries || [];
    renderLibrary();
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
    loadFilamentData(entry.data);
    window.scrollTo({top: 0, behavior: "smooth"});
}

function editLibraryEntry(entry) {
    const name = prompt("Name for this filament (e.g. \"Sunlu PETG Black\"):", entry.name);
    if(name === null) return;
    const note = prompt("Note (optional, e.g. shop, price, remaining amount):", entry.note || "");
    if(note === null) return;
    socket.emit("library_update", {"id": entry.id, "name": name, "note": note});
}

function deleteLibraryEntry(entry) {
    if(!confirm("Remove \"" + entry.name + "\" from the library? (The tags themselves are not changed.)")) return;
    socket.emit("library_delete", {"id": entry.id});
}

function csvValue(value) {
    const text = String(value === undefined || value === null ? "" : value);
    return /[";\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
}

function exportLibrary() {
    const header = ["Name", "Note", "Type", "Manufacturer", "Color", "Nozzle min", "Nozzle max", "Bed min", "Bed max",
        "Weight (g)", "Tags", "Tag UIDs", "Source", "Created", "Last used"];
    const lines = [header.join(";")];
    library.forEach((e) => {
        const d = e.data;
        lines.push([e.name, e.note, d.type, d.manufacturer, d.color, d.range_a.nozzle_min, d.range_a.nozzle_max,
            d.bed_min, d.bed_max, d.weight, e.tag_count, e.uids.join(" "), e.source,
            formatDateTime(e.created), formatDateTime(e.updated)].map(csvValue).join(";"));
    });
    // BOM so that Excel opens umlauts correctly
    downloadTextFile("filament-library.csv", "\ufeff" + lines.join("\r\n"));
}

librarySearch.addEventListener("input", renderLibrary);
