import QtQuick

// Stand-in for DMS's DSlider (qs.DCommon.Widgets): the value, the range and
// the drag state the plugin's slider row uses, with its two signals. A test
// starts a drag by setting isDragging, changes value (or emits
// sliderValueChanged), then ends it with sliderDragFinished.
Item {
    id: slider

    property int value: 50
    property int minimum: 0
    property int maximum: 100
    property int step: 1
    property bool isDragging: false
    property bool wheelEnabled: true
    property bool upDownKeysStep: true
    property string startIcon: ""
    property string endIcon: ""
    property bool iconsClickable: false
    property string unit: ""

    signal sliderValueChanged(int newValue)
    signal sliderDragFinished(int finalValue)

    width: parent ? parent.width : 0
    height: 36
}
