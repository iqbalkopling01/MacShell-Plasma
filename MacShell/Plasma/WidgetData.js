// SPDX-License-Identifier: MIT
// Pure offline-first helpers for MacShell Desktop Widgets (Batteries, Notes, Reminders).
.pragma library

function _classifyUpowerKind(model, isLaptop) {
    if (isLaptop) return "laptop";
    var m = String(model || "");
    if (/head|cloud|buds|pods|ear|audio|speaker/i.test(m)) return "headphones";
    if (/mouse|trackpad|magic/i.test(m)) return "mouse";
    if (/phone|mobile/i.test(m)) return "phone";
    return "device";
}

function mergeBatteryDevices(upowerDevices, kdeConnectDevices) {
    var out = [];
    var seenNames = {};
    if (Array.isArray(upowerDevices)) {
        for (var i = 0; i < upowerDevices.length; ++i) {
            var d = upowerDevices[i];
            if (!d) continue;
            if (!d.isPresent && !d.isLaptopBattery) continue;
            if (d.isLinePower) continue;
            if (d.percentage === null || d.percentage === undefined || d.percentage === "" || typeof d.percentage === "boolean") continue;
            var raw = Number(d.percentage);
            if (!isFinite(raw) || raw < 0) continue;
            var pct = raw <= 1.0 ? Math.round(raw * 100) : Math.round(raw);
            if (pct < 0 || pct > 100) continue;
            var name = d.isLaptopBattery ? "Laptop" : String(d.model || "Device");
            var kind = _classifyUpowerKind(d.model, !!d.isLaptopBattery);
            out.push({
                name: name,
                pct: pct,
                laptop: !!d.isLaptopBattery,
                phone: kind === "phone",
                charging: !!d.charging,
                kind: kind,
                source: "upower"
            });
            seenNames[name.toLowerCase()] = true;
        }
    }
    if (Array.isArray(kdeConnectDevices)) {
        for (var j = 0; j < kdeConnectDevices.length; ++j) {
            var k = kdeConnectDevices[j];
            if (!k || k.paired === false || k.reachable === false) continue;
            if (k.battery === null || k.battery === undefined || k.battery === "" || typeof k.battery === "boolean") continue;
            var b = Number(k.battery);
            if (!isFinite(b) || b < 0 || b > 100) continue;
            var kname = String(k.name || "Phone").trim() || "Phone";
            if (seenNames[kname.toLowerCase()]) continue;
            var ktype = String(k.type || "phone").toLowerCase();
            var kkind = (ktype === "laptop" || ktype === "desktop") ? "laptop" : "phone";
            out.push({
                name: kname,
                pct: Math.round(b),
                laptop: kkind === "laptop",
                phone: kkind === "phone",
                charging: k.charging === true,
                kind: kkind,
                source: "kdeconnect"
            });
            seenNames[kname.toLowerCase()] = true;
        }
    }
    out.sort(function (a, b) {
        var rankA = a.laptop ? 2 : (a.phone ? 1 : 0);
        var rankB = b.laptop ? 2 : (b.phone ? 1 : 0);
        if (rankB !== rankA) return rankB - rankA;
        return 0;
    });
    return out;
}

function parseRemindersMarkdown(text) {
    var t = String(text || "");
    var out = [];
    var lines = t.split("\n");
    for (var i = 0; i < lines.length; ++i) {
        var m = /^\s*[-*]\s*\[( |x|X)\]\s*(.*)$/.exec(lines[i]);
        if (m) out.push({ line: i, done: m[1] !== " ", text: m[2] });
    }
    return out;
}

function toggleReminderLine(text, lineNo) {
    var lines = String(text || "").split("\n");
    if (lineNo < 0 || lineNo >= lines.length) return String(text || "");
    lines[lineNo] = /\[ \]/.test(lines[lineNo])
        ? lines[lineNo].replace("[ ]", "[x]")
        : lines[lineNo].replace(/\[(x|X)\]/, "[ ]");
    return lines.join("\n");
}

function appendReminderLine(text, itemText) {
    var t = String(itemText || "").trim();
    if (t === "") return String(text || "");
    var cur = String(text || "");
    if (cur !== "" && cur.charAt(cur.length - 1) !== "\n") cur += "\n";
    return cur + "- [ ] " + t + "\n";
}
