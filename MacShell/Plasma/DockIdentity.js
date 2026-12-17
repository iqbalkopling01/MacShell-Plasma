// MIT. Desktop identity only: icons, display names and window titles are not IDs.
function clean(value) {
    return String(value || "").replace(/^.*\//, "").replace(/\.desktop$/, "");
}
function add(map, key, entry) {
    if (!key) return;
    var bucket = map[key] || [];
    if (!bucket.some(function(e) { return e.id === entry.id; })) bucket.push(entry);
    map[key] = bucket;
}
function buildIndex(entries) {
    var index = {exact: Object.create(null), folded: Object.create(null), startup: Object.create(null)};
    for (var i = 0; i < entries.length; i++) {
        var e = entries[i], id = clean(e.id);
        add(index.exact, id, e);
        add(index.folded, id.toLowerCase(), e);
        add(index.startup, String(e.startupClass || "").toLowerCase(), e);
    }
    return index;
}
function unique(bucket) { return bucket && bucket.length === 1 ? bucket[0] : null; }
function entry(index, value) {
    var id = clean(value);
    return unique(index.exact[id]) || unique(index.folded[id.toLowerCase()]);
}
function resolve(index, appId, resourceClass, resourceName, desktopFileName) {
    var e = entry(index, desktopFileName) || entry(index, appId);
    var ids = [resourceClass, resourceName, appId];
    for (var i = 0; !e && i < ids.length; i++) {
        var key = clean(ids[i]);
        e = unique(index.startup[key.toLowerCase()]);
    }
    // Preserve ambiguous/unmatched identities instead of guessing from executable
    // prefixes or icons (e.g. separate browser profiles / installed web apps).
    return {key: e ? e.id : "unresolved:" + clean(appId || resourceClass || resourceName), entry: e};
}
function showWindowCell(captureAvailable, represented, minimized) {
    // An icon is not a preview. Minimized windows remain in their application's
    // window list and context menu, so a duplicate icon adds no information.
    return captureAvailable || !represented;
}

function stableRunningOrder(current, previousItems) {
    // KWin's stacking order changes on focus/minimize. Keep existing icons in
    // their Dock positions so a repeated pointer click targets the same app.
    var pending = Object.create(null), result = [];
    current.forEach(function(item) { pending[item.key] = item; });
    previousItems.forEach(function(item) {
        if (item.kind === "app" && pending[item.key]) {
            result.push(pending[item.key]); delete pending[item.key];
        }
    });
    current.forEach(function(item) {
        if (pending[item.key]) { result.push(pending[item.key]); delete pending[item.key]; }
    });
    return result;
}
