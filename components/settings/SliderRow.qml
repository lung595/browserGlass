import QtQuick
import qs.Common
import qs.DCommon.Widgets
import qs.Widgets

// One slider setting. DMS's SliderSetting saves on every change of `value`,
// and each save makes DMS reload the plugin (this page included): dragging the
// handle would rebuild the row under the pointer at each step. This one saves
// when the gesture ends (sliderDragFinished), or straight away when `value` is
// set from elsewhere (loadValue, a test), so a drag stays smooth.
Column {
    id: root

    required property string settingKey
    required property string label
    property string description: ""
    property int defaultValue: 0
    property int value: defaultValue
    property int minimum: 0
    property int maximum: 100
    property string startIcon: ""
    property string endIcon: ""
    property bool iconsClickable: false
    property string unit: ""

    width: parent ? parent.width : 0
    spacing: Theme.spacingS

    // The nearest ancestor that loads and saves values (the page's column),
    // as DMS's QmlUtils.findSettings does. Start at the parent: this row has
    // loadValue and saveValue too.
    function findSettings() {
        for (let item = root.parent; item; item = item.parent) {
            if (item.saveValue !== undefined && item.loadValue !== undefined)
                return item;
        }
        return null;
    }

    function loadValue() {
        const settings = findSettings();
        if (settings && settings.pluginService)
            value = settings.loadValue(settingKey, defaultValue);
    }

    function saveValue() {
        const settings = findSettings();
        if (settings)
            settings.saveValue(settingKey, value);
    }

    Component.onCompleted: loadValue()

    onValueChanged: {
        // A drag changes value at each step; saveValue() runs when it ends
        if (!slider.isDragging)
            saveValue();
    }

    StyledText {
        text: root.label
        font.pixelSize: Theme.fontSizeMedium
        font.weight: Theme.fontWeightMedium
        color: Theme.surfaceText
    }

    StyledText {
        text: root.description
        font.pixelSize: Theme.fontSizeSmall
        color: Theme.surfaceVariantText
        width: parent.width
        wrapMode: Text.WordWrap
        visible: root.description !== ""
    }

    DSlider {
        id: slider
        objectName: "slider"
        upDownKeysStep: false
        width: parent.width
        value: root.value
        minimum: root.minimum
        maximum: root.maximum
        startIcon: root.startIcon
        endIcon: root.endIcon
        iconsClickable: root.iconsClickable
        unit: root.unit
        wheelEnabled: false
        onSliderValueChanged: newValue => {
            root.value = newValue;
        }
        onSliderDragFinished: root.saveValue()
    }
}
