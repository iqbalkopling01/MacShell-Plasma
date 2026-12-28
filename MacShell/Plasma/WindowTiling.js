// SPDX-License-Identifier: MIT
// Pure geometry math for Tahoe Window -> Move & Resize and Stage Manager strip selection.
.pragma library

var STAGE_MAX_STREAMS = 4;

var HALF_PRESETS = [
    { id: "left",   label: "Left",   keyHint: "←" },
    { id: "right",  label: "Right",  keyHint: "→" },
    { id: "top",    label: "Top",    keyHint: "↑" },
    { id: "bottom", label: "Bottom", keyHint: "↓" }
];

var QUARTER_PRESETS = [
    { id: "topLeft",     label: "Top Left",     keyHint: "1" },
    { id: "topRight",    label: "Top Right",    keyHint: "2" },
    { id: "bottomLeft",  label: "Bottom Left",  keyHint: "3" },
    { id: "bottomRight", label: "Bottom Right", keyHint: "4" }
];

var ACTION_PRESETS = [
    { id: "center",  label: "Center",  keyHint: "C" },
    { id: "fill",    label: "Fill",    keyHint: "F" },
    { id: "restore", label: "Restore", keyHint: "R" }
];

function usableWorkArea(monitor, topInset, bottomInset) {
    var x = monitor && isFinite(Number(monitor.x)) ? Number(monitor.x) : 0;
    var y = monitor && isFinite(Number(monitor.y)) ? Number(monitor.y) : 0;
    var w = monitor && isFinite(Number(monitor.width)) ? Number(monitor.width) : 1920;
    var h = monitor && isFinite(Number(monitor.height)) ? Number(monitor.height) : 1080;
    var top = isFinite(Number(topInset)) ? Math.max(0, Number(topInset)) : 0;
    var bottom = isFinite(Number(bottomInset)) ? Math.max(0, Number(bottomInset)) : 0;
    return {
        x: x,
        y: y + top,
        width: Math.max(100, w),
        height: Math.max(80, h - top - bottom)
    };
}

function computeTileGeometry(area, current, preset, margin) {
    var m = isFinite(Number(margin)) ? Math.max(0, Math.min(64, Math.round(Number(margin)))) : 8;
    var innerX = Math.round(area.x + m);
    var innerY = Math.round(area.y + m);
    var innerW = Math.max(100, Math.round(area.width - 2 * m));
    var innerH = Math.max(80, Math.round(area.height - 2 * m));
    var halfW = Math.floor((innerW - m) / 2);
    var rightW = innerW - m - halfW;
    var rightX = innerX + halfW + m;
    var halfH = Math.floor((innerH - m) / 2);
    var bottomH = innerH - m - halfH;
    var bottomY = innerY + halfH + m;
    switch (preset) {
    case "left":        return { x: innerX, y: innerY, width: halfW,  height: innerH };
    case "right":       return { x: rightX, y: innerY, width: rightW, height: innerH };
    case "top":         return { x: innerX, y: innerY, width: innerW, height: halfH };
    case "bottom":      return { x: innerX, y: bottomY, width: innerW, height: bottomH };
    case "topLeft":     return { x: innerX, y: innerY, width: halfW,  height: halfH };
    case "topRight":    return { x: rightX, y: innerY, width: rightW, height: halfH };
    case "bottomLeft":  return { x: innerX, y: bottomY, width: halfW,  height: bottomH };
    case "bottomRight": return { x: rightX, y: bottomY, width: rightW, height: bottomH };
    case "fill":        return { x: innerX, y: innerY, width: innerW, height: innerH };
    case "center":
        var cw = current && Number(current.width) >= 100
            ? Math.min(innerW, Math.round(Number(current.width)))
            : Math.round(innerW * 0.72);
        var ch = current && Number(current.height) >= 80
            ? Math.min(innerH, Math.round(Number(current.height)))
            : Math.round(innerH * 0.78);
        return {
            x: Math.round(area.x + (area.width - cw) / 2),
            y: Math.round(area.y + (area.height - ch) / 2),
            width: cw,
            height: ch
        };
    default:
        return null;
    }
}

function selectStageWindows(windows, activeWindowId, monitorName, desktopId, maxCount) {
    var cap = Math.min(STAGE_MAX_STREAMS, Math.max(0, Number(maxCount === undefined ? STAGE_MAX_STREAMS : maxCount) || 0));
    if (!Array.isArray(windows) || cap <= 0) return [];
    var filtered = [];
    for (var i = 0; i < windows.length; ++i) {
        var w = windows[i];
        if (!w || !w.windowId) continue;
        if (String(w.windowId) === String(activeWindowId || "")) continue;
        if (w.onCurrentActivity === false) continue;
        if (monitorName && w.output && String(w.output) !== String(monitorName)) continue;
        var ids = Array.isArray(w.desktopIds) ? w.desktopIds : [];
        if (desktopId && !w.onAllDesktops && ids.length > 0 && ids.indexOf(String(desktopId)) < 0) continue;
        filtered.push(w);
    }
    filtered.sort(function (a, b) {
        var sa = a.state && isFinite(Number(a.state.stackingIndex)) ? Number(a.state.stackingIndex) : 0;
        var sb = b.state && isFinite(Number(b.state.stackingIndex)) ? Number(b.state.stackingIndex) : 0;
        if (sb !== sa) return sb - sa;
        return String(a.windowId).localeCompare(String(b.windowId));
    });
    return filtered.slice(0, cap);
}

function stageStripOverlaps(clients, monitor, activeDesktopId, stripRect) {
    var result = { fullscreen: false, overlaps: false };
    if (!Array.isArray(clients) || !monitor || !stripRect) return result;
    var monId = monitor.id;
    var wsId = activeDesktopId || (monitor.activeWorkspace ? String(monitor.activeWorkspace.id) : "");
    for (var i = 0; i < clients.length; ++i) {
        var c = clients[i];
        if (!c || c.hidden || c.monitor !== monId) continue;
        if (wsId && c.workspace && String(c.workspace.id) !== wsId) continue;
        if (c.fullscreen === 2) {
            result.fullscreen = true;
            result.overlaps = true;
            return result;
        }
        var at = c.at || [0, 0], sz = c.size || [0, 0];
        var x0 = Number(at[0]) || 0, y0 = Number(at[1]) || 0;
        var x1 = x0 + (Number(sz[0]) || 0), y1 = y0 + (Number(sz[1]) || 0);
        if (x0 < stripRect.x + stripRect.width && x1 > stripRect.x
                && y0 < stripRect.y + stripRect.height && y1 > stripRect.y) {
            result.overlaps = true;
        }
    }
    return result;
}
