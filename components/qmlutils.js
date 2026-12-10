.pragma library

// DMS's QmlUtils.findSettings, which a plugin cannot import (DMS reaches it by
// a relative path): the nearest item from `item` up that loads and saves
// values (the settings page's column), or null. Used by SliderRow and SiteList.
function findSettings(item) {
    for (; item; item = item.parent) {
        if (item.saveValue !== undefined && item.loadValue !== undefined)
            return item;
    }
    return null;
}
