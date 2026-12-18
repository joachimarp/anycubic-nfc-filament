const socket = io();

// Current tag operation: null, "read", "write" or "dump"
var currentOp = null;
// Batch mode state
var batchCount = 0;
var lastUid = null;
var batchData = null;

const ERROR_TEXTS = {
    "read_failed": "Einlesen fehlgeschlagen. Bitte den Tag abnehmen, warten bis das Licht am Leser rot ist, und erneut auflegen.",
    "write_failed": "Schreiben fehlgeschlagen. Bitte den Tag abnehmen, warten bis das Licht am Leser rot ist, und erneut auflegen.",
    "verify_failed": "Der Tag wurde beschrieben, aber die Prüfung danach hat falsche Daten gefunden (wurde der Tag bewegt?). " + "Lass den Tag liegen, er wird noch einmal beschrieben."
};

function downloadTextFile(filename, content) {
    const blob = new Blob([content], { type: filename.endsWith(".csv") ? "text/csv" : "text/plain" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(link.href);
}

function updateConnectionState(connected) {
    if(connected) {
        document.getElementById("connectionDotStyle").innerHTML = "";
        document.getElementById("connectionState").innerHTML = "verbunden";
    } else {
        document.getElementById("connectionDotStyle").innerHTML = "#connectionDot {background-color: #ed143d;}";
        document.getElementById("connectionState").innerHTML = "nicht verbunden";
    }
}

function showElement(id, show) {
    document.getElementById(id).style.display = show ? "" : "none";
}

/**
 * Show the overlay
 * @param state "wait", "success" or "hidden"
 * @param errorText Optional error text
 */
function updateNFCOverlay(state, errorText = null) {
    const body = document.getElementById("body");
    if(state === "hidden") {
        body.style = "";
        showElement("backdrop", false);
        return;
    }
    body.style = "overflow: hidden";
    showElement("backdrop", true);
    showElement("nfcImage", state === "wait");
    showElement("nfcSuccessIcon", state === "success");

    const error = document.getElementById("nfcError");
    error.innerText = errorText || "";
    showElement("nfcError", !!errorText);

    const batchInfo = document.getElementById("nfcBatchInfo");
    if(currentOp === "write" && batchData && batchCount > 0) {
        batchInfo.innerText = batchCount + (batchCount === 1 ? " Tag" : " Tags") + " erfolgreich beschrieben \u2713";
        showElement("nfcBatchInfo", true);
    } else {
        showElement("nfcBatchInfo", false);
    }

    if(state === "success") {
        document.getElementById("nfcTitle").innerText = "Tag erfolgreich beschrieben";
        document.getElementById("nfcHint").innerText = "Die Daten wurden geschrieben und geprüft. Du kannst den Tag abnehmen.";
    } else if(currentOp === "write" && batchData && batchCount > 0) {
        document.getElementById("nfcTitle").innerText = "Nächster Tag, bitte";
        document.getElementById("nfcHint").innerText = "Nimm den Tag ab und leg den nächsten auf den Leser. " + "Klicke auf \u201eFertig\u201c, wenn du alle beschrieben hast.";
    } else {
        document.getElementById("nfcTitle").innerText = "Warte auf NFC-Tag\u2026";
        document.getElementById("nfcHint").innerText = "Bitte lege den NFC-Tag auf den Leser und lass ihn liegen, " + "bis sich dieses Fenster von selbst schließt.";
    }
    document.getElementById("nfcCancelBtn").innerText =
        (currentOp === "write" && batchData && batchCount > 0) ? "Fertig" : "Abbrechen";
    showElement("nfcCancelBtn", state !== "success");
}

function readTag() {
    currentOp = "read";
    updateNFCOverlay("wait");
    socket.emit("read_tag");
}

function sendWrite(excludeUid) {
    socket.emit("write_tag", {"data": batchData, "exclude_uid": excludeUid});
}

function writeTag() {
    if(document.getElementById("spoolForm").reportValidity()) {
        currentOp = "write";
        batchCount = 0;
        lastUid = null;
        batchData = getFilamentData();
        updateNFCOverlay("wait");
        sendWrite(null);
    }
}

function isBatchMode() {
    return document.getElementById("batchMode").checked;
}

function createDump() {
    currentOp = "dump";
    updateNFCOverlay("wait");
    socket.emit("create_dump");
}

function cancelNFC() {
    socket.emit("cancel_nfc");
}

socket.on("nfc_state", (data) => {
    updateConnectionState(data.reader_connected);
});

socket.on("read_done", (data) => {
    if(currentOp !== "read" || data.result === "canceled") return;
    if(data.success) {
        currentOp = null;
        loadFilamentData(data.data);
        updateNFCOverlay("hidden");
        highlightLibraryEntry(data.library_id);
    } else {
        updateNFCOverlay("wait", ERROR_TEXTS[data.result] || ERROR_TEXTS["read_failed"]);
        setTimeout(() => { if(currentOp === "read") socket.emit("read_tag"); }, 1000);
    }
});

socket.on("write_done", (data) => {
    if(currentOp !== "write" || data.result === "canceled") return;
    if(data.success) {
        highlightLibraryEntry(data.library_id);
        if(isBatchMode()) {
            batchCount += 1;
            lastUid = data.uid;
            updateNFCOverlay("wait");
            sendWrite(lastUid);  // Wait for the next (different) tag
        } else {
            currentOp = null;
            updateNFCOverlay("success");
            setTimeout(() => { if(currentOp === null) updateNFCOverlay("hidden"); }, 1500);
        }
    } else {
        updateNFCOverlay("wait", ERROR_TEXTS[data.result] || ERROR_TEXTS["write_failed"]);
        setTimeout(() => { if(currentOp === "write") sendWrite(null); }, 1000);
    }
});

socket.on("dump_done", (data) => {
    if(currentOp !== "dump" || data.result === "canceled") return;
    if(data.success) {
        currentOp = null;
        downloadTextFile(data.filename, data.data);
        updateNFCOverlay("hidden");
    } else {
        updateNFCOverlay("wait", ERROR_TEXTS[data.result] || ERROR_TEXTS["read_failed"]);
        setTimeout(() => { if(currentOp === "dump") socket.emit("create_dump"); }, 1000);
    }
});

socket.on("canceled", () => {
    currentOp = null;
    batchData = null;
    batchCount = 0;
    updateNFCOverlay("hidden");
});

socket.on("library", (entries) => {
    updateLibrary(entries);
});

socket.on("settings", (s) => {
    applySettings(s);
});

socket.on("ha_status", (status) => {
    showHAStatus(status);
});

socket.on("ha_test_result", (result) => {
    showMessage("haTestResult", result.ok, result.message);
});

socket.on("user_presets", (presets) => {
    updateUserPresets(presets);
});

socket.on("disconnect", () => {
    updateConnectionState(false);
});

setInterval(() => {
    socket.emit("ping");
}, 1000);
