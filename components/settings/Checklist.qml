pragma ComponentBehavior: Bound
import QtQuick
import qs.Common
import qs.Widgets
import qs.DCommon.Widgets
import "../logic.js" as Logic

// What the glass needs, one row per check (Logic.checklistRows()): OK, or
// what is wrong in plain words with a Fix, and a Revert once fixed. The
// buttons call the daemon (checklistFix(), checklistRevert()), which
// remembers each Fix. The other warnings of the status follow, text only.
Rectangle {
    id: card

    // The settings page root: daemon, vars, status
    required property var settings
    property string title: ""
    property string help: ""

    // Read from DMS's store, not the page's pluginData: the daemon's saves
    // reach it at once
    readonly property var cur: Logic.buildSettings(SettingsData.getPluginSettingsForPlugin(Logic.PLUGIN_ID), SettingsData.blurEnabled, SessionData.isLightMode, false)
    readonly property var reverts: SettingsData.getPluginSetting(Logic.PLUGIN_ID, "reverts", {})
    readonly property var rows: Logic.checklistRows(card.settings.status, card.cur, card.reverts, {
        "blurManaged": typeof SettingsData.isManaged === "function" && SettingsData.isManaged("blurEnabled") === true,
        "syncing": card.settings.vars.syncing === true,
        "lastSync": card.settings.vars.lastSync || null
    })

    width: parent ? parent.width : 0
    height: column.implicitHeight + Theme.spacingM * 2
    radius: Theme.cornerRadius
    color: Theme.surfaceContainerHigh

    // The row's text: literals here, so the translation tools see them
    function rowText(row) {
        switch (row.id + ":" + row.state) {
        case "glass:problem":
            return I18n.trFor("browserGlass", "The Glass switch is off, so the browsers look as usual. Fix turns it on.");
        case "glass:ok":
            return I18n.trFor("browserGlass", "Glass switch is on");
        case "blur:problem":
            return I18n.trFor("browserGlass", "DMS background blur is off, so there is no blur behind the browsers. Fix turns it on in DMS.");
        case "blur:stuck":
            return I18n.trFor("browserGlass", "DMS background blur is off and your administrator locks it. Ask them to turn it on.");
        case "blur:ok":
            return I18n.trFor("browserGlass", "DMS background blur is on");
        case "opaque:problem":
            return I18n.trFor("browserGlass", "The browsers are 100% opaque, so there is nothing to see through. Fix sets them to 85%. DMS windows are not changed.");
        case "opaque:ok":
            return I18n.trFor("browserGlass", "The browsers are see-through");
        case "live:problem":
            return I18n.trFor("browserGlass", "Live control is off, so glass changes wait for a browser restart. Fix turns it on (it adds a small add-on to each browser).");
        case "live:ok":
            return I18n.trFor("browserGlass", "Live control is on");
        case "rfp:problem":
            return I18n.trFor("browserGlass", "%1 keeps web pages light because privacy.resistFingerprinting is on. Fix turns it off in the affected profiles. Privacy trade-off: websites can recognise your browser more easily. Restart the browser afterwards.").arg(row.arg);
        case "rfp:ok":
            return I18n.trFor("browserGlass", "privacy.resistFingerprinting is off in the profiles Browser Glass fixed. Restart the browser if pages still look light.");
        case "rfp:stuck":
            return I18n.trFor("browserGlass", "privacy.resistFingerprinting is still on: something outside Browser Glass sets it (librewolf.overrides.cfg or your own user.js), or user.js is read-only. Change it there, or Revert.");
        }
        const w = row.warning || {};
        const text = I18n.trFor("browserGlass", Logic.warningText(w.code));
        return w.family ? Logic.familyName(w.family) + ": " + text : text;
    }

    Column {
        id: column
        x: Theme.spacingM
        y: Theme.spacingM
        width: parent.width - Theme.spacingM * 2
        spacing: Theme.spacingS

        StyledText {
            width: parent.width
            text: card.title
            font.pixelSize: Theme.fontSizeLarge
            font.weight: Theme.fontWeightMedium
            color: Theme.surfaceText
        }

        StyledText {
            visible: card.help !== ""
            width: parent.width
            text: card.help
            wrapMode: Text.WordWrap
            font.pixelSize: Theme.fontSizeSmall
            color: Theme.surfaceVariantText
        }

        Repeater {
            model: card.rows

            Row {
                id: line
                required property var modelData
                readonly property bool good: modelData.state === "ok"

                objectName: modelData.state === "info" ? "checkInfo" : "check:" + modelData.id
                width: column.width
                spacing: Theme.spacingS

                DIcon {
                    id: mark
                    name: line.good ? "check_circle" : "warning"
                    size: Theme.iconSizeMedium
                    color: line.good ? Theme.success : Theme.warning
                    anchors.verticalCenter: parent.verticalCenter
                }

                StyledText {
                    objectName: "checkText"
                    width: line.width - mark.width - buttons.width - line.spacing * 2
                    text: card.rowText(line.modelData)
                    wrapMode: Text.WordWrap
                    font.pixelSize: Theme.fontSizeSmall
                    color: line.good ? Theme.surfaceVariantText : Theme.surfaceText
                    anchors.verticalCenter: parent.verticalCenter
                }

                Row {
                    id: buttons
                    spacing: Theme.spacingXS
                    anchors.verticalCenter: parent.verticalCenter

                    DButton {
                        objectName: "checkFix:" + line.modelData.id
                        visible: line.modelData.fix
                        text: I18n.trFor("browserGlass", "Fix")
                        variant: "tonal"
                        enabled: card.settings.daemon !== null
                        onClicked: card.settings.daemon.checklistFix(line.modelData.id)
                    }

                    DButton {
                        objectName: "checkRevert:" + line.modelData.id
                        visible: line.modelData.revert
                        text: I18n.trFor("browserGlass", "Revert")
                        variant: "outlined"
                        enabled: card.settings.daemon !== null
                        onClicked: card.settings.daemon.checklistRevert(line.modelData.id)
                    }
                }
            }
        }
    }
}
