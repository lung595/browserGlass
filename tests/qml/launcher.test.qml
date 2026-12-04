import QtQuick
import qs.Common
import qs.Services
import "components/logic.js" as Logic
import "components/launcher.js" as Launcher

// BrowserGlassLauncher.qml and components/launcher.js: which queries are
// ours (French and English phrases, shortcuts), the items for each command
// (ids, ranks, comments for the current site, as active-site answers it),
// the empty list, the plan of each action
// (what it saves, its toasts) and the toast once its sync is done. A fake
// daemon records what the launcher asks of it; Controller.qml calls
// getItems() as DMS's launcher does (plugin view, global search).
Item {
    id: root

    Harness {
        id: t
    }

    readonly property string pid: "browserGlass"
    // Every command, as "glass" alone lists them
    readonly property var every: ["on", "off", "exclude", "include", "list", "opacity", "clipboard", "status", "sync", "settings"]

    property var launcher: null
    property var daemon: null

    Component {
        id: controller
        Controller {}
    }

    Component {
        id: launcherComponent
        BrowserGlassLauncher {
            pluginService: PluginService
        }
    }

    // What the launcher asks of the daemon; site: what siteFor() answers
    Component {
        id: daemonComponent
        QtObject {
            property var calls: []
            property var site: null
            property bool glassOn: true
            function toggle() {
                glassOn = !glassOn;
                return true;
            }
            property var lastProvisional: null
            function siteFor(provisional) {
                calls = calls.concat([["siteFor"]]);
                lastProvisional = provisional;
                return site;
            }
            function launcherAction(a) {
                calls = calls.concat([["launcherAction", a]]);
            }
            function glassCommand(cmd) {
                calls = calls.concat([["glassCommand", cmd]]);
            }
        }
    }

    function fixture(name) {
        return Logic.parseActiveSite(t.readFile("contract/active-site-" + name + ".json"), 0);
    }

    function fresh(excluded) {
        PluginService.reset();
        SettingsData.reset();
        SettingsData.pluginSettings = {
            "browserGlass": {
                "enabled": true,
                "excludedSites": excluded || []
            }
        };
        if (root.daemon)
            root.daemon.destroy();
        root.daemon = daemonComponent.createObject(root);
        const instances = {};
        instances[root.pid] = root.daemon;
        PluginService.pluginDaemonInstances = instances;
        if (!root.launcher)
            root.launcher = launcherComponent.createObject(root);
    }

    function items(query) {
        return root.launcher.getItems(query);
    }
    function cmds(query) {
        return items(query).map(i => i.bgCmd);
    }
    // A query as text: null, "list:<filter>" or its commands, best first
    // ("exclude, off", "opacity 70", "opacity -10")
    function ask(query, pluginView) {
        const q = Launcher.queryFor(query, pluginView === true);
        if (q === null)
            return null;
        if (q.list)
            return "list:" + q.filter;
        return q.cmds.map(c => c.value !== undefined && c.value !== null ? c.cmd + " " + c.value : (typeof c.delta === "number" ? c.cmd + " " + (c.delta > 0 ? "+" : "") + c.delta : c.cmd)).join(", ");
    }
    function corpus(name, pairs) {
        t.check(name, pairs.map(p => [p[0], ask(p[0])]), pairs);
    }

    Component.onCompleted: t.steps([
        {
            "run": () => {
                root.fresh([]);
                // --- The manifest -------------------------------------------
                const manifest = JSON.parse(t.readFile("plugin.json"));
                t.check("plugin.json: the launcher component", manifest.components.launcher, "./BrowserGlassLauncher.qml");
                t.ok("plugin.json: the launcher capability", manifest.capabilities.indexOf("launcher") >= 0);
                t.check("plugin.json: the trigger", manifest.trigger, "glass");
                t.check("the launcher's own trigger and id", [root.launcher.trigger, root.launcher.pluginId], ["glass", "browserGlass"]);
                t.check("the same error codes as logic.js", Launcher.SITE_ERRORS, Logic.SITE_ERRORS);

                // --- PluginService.togglePlugin (dms ipc call plugins toggle) --
                // DMS picks the launcher instance first, then needs toggle()
                const picked = root.launcher || PluginService.pluginDaemonInstances[root.pid];
                t.check("togglePlugin finds a toggle()", typeof picked.toggle, "function");
                t.check("it flips the daemon's glass, twice", [picked.toggle(), root.daemon.glassOn, picked.toggle(), root.daemon.glassOn], [true, false, true, true]);
                PluginService.pluginDaemonInstances = {};
                t.check("no daemon: false", root.launcher.toggle(), false);
                root.fresh([]);

                // --- Queries ------------------------------------------------
                t.check("not ours", ["", "g", "gsettings", "glassy", "gsx", "list", "firefox", " gl", "glass-on"].map(q => items(q).length), [0, 0, 0, 0, 0, 0, 0, 0, 0]);
                t.check("not ours: null", [null, undefined].map(q => Launcher.parseQuery(q)), [null, null]);
                const every = root.every;
                t.check("gs: every command, most useful first", cmds("gs"), every);
                t.check("glass, verre, vitre, browser glass: the same", ["glass", "verre", "Vitre", "browser glass"].map(cmds), [every, every, every, every]);
                t.check("a trailing space", cmds("gs "), every);
                t.check("any case: GS Fix is exclude", cmds("GS Fix"), ["exclude"]);
                t.check("prefixes", ["gs b", "gs f", "gs u", "gs l", "gs o", "gs on", "glass of", "gs unb", "verre ex", "gs s"].map(cmds), [["exclude"], ["exclude"], ["include"], ["list"], ["on", "off", "opacity"], ["on"], ["off"], ["include"], ["exclude"], ["status", "sync", "settings"]]);
                t.check("an unknown word: nothing", cmds("gs zzz"), []);
                t.check("parseQuery", Launcher.parseQuery("  Glass  LIST  proton me "), {
                    "word": "list",
                    "rest": "proton me"
                });
                t.check("commandOf: new and old names", ["on", "FIX", "blist", "unb", "l", "o", "", "nope", "exclude", "include", "resync", "sett"].map(Launcher.commandOf), ["on", "exclude", "exclude", "include", "list", "", "", "", "exclude", "include", "sync", "settings"]);

                // --- Items ----------------------------------------------------
                const all = items("gs");
                t.check("unique ids", new Set(all.map(i => i.id)).size, 10);
                t.check("ids", all.map(i => i.id), every.map(c => "browserGlass:" + c));
                t.check("_preScored keeps the order", all.map(i => i._preScored), [1000, 999, 998, 997, 996, 995, 994, 993, 992, 991]);
                t.check("icons", all.map(i => i.icon), ["material:blur_on", "material:blur_off", "material:block", "material:undo", "material:list", "material:opacity", "material:content_paste", "material:info", "material:sync", "material:settings"]);
                t.check("keywords: name and old names", all[2].keywords, ["exclude", "blist", "fix"]);
                t.check("names", all.map(i => i.name), ["Turn the glass on", "Turn the glass off", "Exclude the current site", "Put the current site back under glass", "Excluded sites", "Glass opacity", "Exclude copied URL", "Glass status", "Sync", "Browser Glass settings"]);
                t.check("what Enter does", all.slice(5).map(i => i.comment), ["Now 85% — Enter: open the opacity settings, or type a value such as glass 70", "The site of the copied URL, with its subdomains", "No status yet", "Apply the settings to the browsers now", "Open the plugin's settings page"]);
                t.check("no value: opacity opens its settings", [all[5].bgCmd, all[5].bgValue], ["opacity", null]);
                t.check("glass state and list count", [all[0].comment, all[4].comment], ["Glass is on", "No excluded sites"]);
                t.check("the site is still unknown", [all[2].comment, all[2].bgSite], ["Finding the current site…", null]);
                t.check("the daemon was asked for it", root.daemon.calls.filter(c => c[0] === "siteFor").length > 0, true);
                root.daemon.calls = [];
                items("gs on");
                items("gs list");
                t.check("no site asked for on, off or list", root.daemon.calls, []);
                SettingsData.setPluginSetting(root.pid, "glassEnabled", false);
                t.check("glass off shown", items("gs on")[0].comment, "Glass is off");
            }
        },
        {
            "run": () => {
                root.fresh([]);
                // --- Phrases, French and English ---------------------------------
                corpus("short forms, French", [["verre off", "off"], ["verre on", "on"], ["verre 70", "opacity 70"], ["exclure site", "exclude"], ["remettre site", "include"], ["sites exclus", "list:"], ["état verre", "status"], ["sync verre", "sync"], ["réglages verre", "settings"]]);
                corpus("short forms, English", [["glass off", "off"], ["glass 70", "opacity 70"], ["glass 70%", "opacity 70"], ["glass 70 %", "opacity 70"], ["exclude site", "exclude"], ["include site", "include"], ["excluded sites", "list:"], ["glass status", "status"], ["glass sync", "sync"], ["glass settings", "settings"]]);
                corpus("phrases, French", [["désactive la transparence", "off"], ["ne mets pas de verre sur ce site", "exclude, off"], ["exclure le lien copié", "clipboard"], ["rends le verre plus transparent", "opacity -10"], ["active le verre", "on"], ["pas de verre ici", "exclude, off"], ["réactive le verre ici", "include, on"], ["retire ce site des exclusions", "include, list"], ["exclure ce site", "exclude"], ["débloquer ce site", "include"], ["moins opaque", "opacity -10"], ["plus opaque", "opacity +10"], ["opacité du verre", "opacity"], ["opacité 50", "opacity 50"], ["liste des sites exclus", "list:"], ["sites exclus git", "list:git"], ["synchroniser le verre", "sync"], ["paramètres du verre", "settings"], ["état du verre", "status"], ["supprime le verre", "off"]]);
                corpus("phrases, English", [["turn the glass off", "off"], ["turn the glass on", "on"], ["no glass on this site", "exclude, off"], ["put this site back under glass", "include, on"], ["exclude the copied url", "clipboard"], ["more opaque", "opacity +10"], ["more transparent", "opacity -10"], ["less transparent", "opacity +10"], ["exclude this site", "exclude"], ["block this site", "exclude"], ["unblock this site", "include"], ["glass off here", "exclude, off"], ["remove this site from the list", "include, list"], ["show excluded sites", "list:"], ["excluded sites git", "list:git"], ["glass off for the copied link", "clipboard, off"], ["status of the glass", "status"], ["open glass settings", "settings"], ["browser glass settings", "settings"], ["disable glass", "off"]]);
                corpus("accents, case and punctuation do not count", [["desactive la transparence", "off"], ["ETAT DU VERRE", "status"], ["Désactive le verre !", "off"], ["exclure l'url copiée", "clipboard"], ["verre, 70 %", "opacity 70"], ["opacité 60 pour cent", "opacity 60"], ["verre à 60 pourcent", "opacity 60"]]);
                corpus("the last word cut short", [["exclure si", "exclude"], ["exclude si", "exclude"], ["désactive le ve", "off"], ["sync ver", "sync"], ["verre of", "off"], ["désactive le verre sur ce si", "exclude, off"], ["sites excl", "list:"], ["exclure si ", null]]);
                corpus("one typo in a word of 5 letters or more", [["exlure site", "exclude"], ["désactive la trasparence", "off"], ["dsactive le verre", "off"], ["glass setings", "settings"], ["exclude the coppied url", "clipboard"], ["glas off", null]]);
                corpus("opacity: kept within 20 and 100, transparency is its complement", [["verre 10", "opacity 20"], ["verre 0", "opacity 20"], ["glass 150", "opacity 100"], ["glass 100", "opacity 100"], ["transparence 30", "opacity 70"], ["transparence 90", "opacity 20"], ["transparency 70", "opacity 30"]]);
                corpus("a swap of two neighbour letters is one typo", [["exculre site", "exclude"], ["désactvie le verre", "off"], ["glass statsu", "status"], ["excluded sitse", "list:"], ["exclure sitte", "exclude"]]);
                corpus("a common word one letter from ours is no typo", [["supprimer le titre", null], ["enlever le titre", null], ["mettre un titre", null], ["mettre à la terre", null], ["remove the class", null], ["class on", null], ["turn off there", null], ["power off here", null], ["unlock this page", null], ["clock here", null], ["remote site", null], ["black page", null], ["mets la plage", null], ["vivre sans", null]]);
                corpus("a change: a sign, or more and less with a number", [["increase opacity by 20", "opacity +20"], ["augmente l'opacité de 20", "opacity +20"], ["baisse l'opacité de 10", "opacity -10"], ["lower opacity by 30", "opacity -30"], ["more transparent by 20", "opacity -20"], ["plus transparent de 20", "opacity -20"], ["glass +10", "opacity +10"], ["verre -10", "opacity -10"], ["opacité +10", "opacity +10"], ["transparence +10", "opacity -10"], ["monte l'opacité", "opacity +10"]]);
                corpus("a number with another intent: only with % or next to the glass word", [["glass off for 5 minutes", "off"], ["désactive le verre 10 min", "off"], ["turn the glass off for 1 hour", "off"], ["verre sur 2 écrans", null], ["glass off 50%", "opacity 50, off"], ["verre off 50 percent", "opacity 50, off"]]);
                corpus("negations: n't, and plus without a quality word", [["don't put glass on this site", "exclude, off"], ["don’t put glass on this site", "exclude, off"], ["don't exclude this site", "include"], ["don't turn off glass", "on"], ["don't disable glass", "on"], ["ne mets plus de transparence sur ce site", "exclude, off"], ["no more transparency on this site", "exclude, off"], ["plus de verre sur ce site", "exclude, off"], ["aucun verre sur ce site", "exclude, off"], ["plus transparent", "opacity -10"]]);
                corpus("putting the site in the list excludes it", [["mets ce site dans les exclusions", "exclude, list"], ["put this site in the excluded list", "exclude, list"], ["ajoute ce site aux exclusions", "exclude, list"], ["add this site to excluded sites", "exclude, list"], ["enable exclusion for this site", "exclude, list"], ["ne mets pas ce site dans les exclusions", "include, list"]]);
                corpus("list synonyms", [["sites bloqués", "list:"], ["blocked sites", "list:"], ["blacklisted sites", "list:"], ["liste noire", "list:"], ["excluded site", "list:"], ["liste des exclusions", "list:"], ["voir les exclusions", "list:"], ["show exclusions", "list:"], ["liste des sites exclus du verre", "list:"]]);
                corpus("the words after the list filter it", [["excluded sites info", "list:info"], ["excluded sites page", "list:page"], ["excluded sites on", "list:on"], ["sites exclus li", "list:li"], ["sites exclus links", "list:links"], ["excluded si", "list:"]]);
                corpus("more words: tab, domain, blur, ignore, allow, config", [["ignore this site", "exclude"], ["skip this site", "exclude"], ["allow this site", "include"], ["unexclude site", "include"], ["stop excluding this site", "include"], ["exclude this tab", "exclude"], ["exclure cet onglet", "exclude"], ["exclure ce domaine", "exclude"], ["blur off", "off"], ["flou off", "off"], ["configure glass", "settings"], ["stop glass", "off"], ["start glass", "on"], ["éteignez le verre", "off"], ["remettez le verre", "on"]]);
                corpus("an intent aimed at something else is not ours", [["disable javascript on this site", null], ["block ads on this site", null], ["bloquer les pubs sur ce site", null], ["désactiver les notifications du site", null], ["supprimer les cookies du site", null], ["glass off for youtube", null], ["glass off for yo", "off"], ["exclude youtube.com", null]]);
                corpus("an object aimed at something else is not ours", [["désactiver le verre sur github", null], ["désactive le verre pour youtube", null], ["turn off glass for youtube", null], ["disable the glass on github", null], ["pas de verre pour github.com", null], ["enlève le verre de youtube", null], ["remets le verre sur youtube", null], ["réactive le verre pour github", null], ["exclure le site github.com", null], ["exclude site github.com", null], ["mets le verre en pause", null], ["mets le verre à jour", null], ["remove page numbers", null], ["remove page breaks", null], ["remove pages from pdf", null], ["enlever les pages blanches", null], ["remove site from favorites", null], ["supprimer le site des favoris", null], ["more opaque glass bottle", null]]);
                corpus("but not an ignored word, and a shortcut's glass word may be followed by anything", [["désactive le verre partout", "off"], ["turn the glass on everywhere", "on"], ["désactive le verre du navigateur", "off"], ["exclure ce site internet", "exclude"], ["exclure le site en cours", "exclude"], ["désactive le verre complètement", "off"], ["glass switch off", "off"]]);
                corpus("a plural acts on the site only with a list word", [["supprimer des pages", null], ["rétablir les onglets", null], ["remettre les onglets", null], ["retire des exclusions", "include, list"], ["add to blacklist", "exclude, list"]]);
                corpus("the DMS opacity: a default word with a glass word", [["glass default", "opacity default"], ["verre par défaut", "opacity default"], ["opacité par défaut", "opacity default"], ["default opacity", "opacity default"], ["reset opacity", "opacity default"], ["réinitialiser l'opacité", "opacity default"], ["verre dms", "opacity default"], ["glass auto", "opacity default"], ["verre déf", "opacity default"], ["glass 70 default", "opacity 70"], ["reset site", null], ["dms settings", null], ["default", null]]);
                corpus("a whole ignored word last is no object being typed", [["default browser", null], ["disable browser", null], ["disable web", null], ["disable browserg", "off"]]);
                corpus("the plural of ours, or a common word, is no typo", [["plus de verres", null], ["on verra", null], ["coupe ongles", null], ["supprimer les domaines", null]]);
                corpus("after a number, a last word cut short is a % word", [["verre de 25 cl", null], ["verre 70 pou", "opacity 70"], ["verre de 25 cl ", null]]);
                corpus("blacklist: the list, or the site in it", [["remove this site from the blacklist", "include, list"], ["enlève ce site de la liste noire", "include, list"], ["show blacklist", "list:"], ["show the blacklist", "list:"], ["blacklist this site", "exclude, list"], ["blacklist", null], ["blacklist github", null]]);
                corpus("a negation alone takes an object, not a verb", [["le verre ne marche pas", null], ["le verre ne fonctionne pas", null], ["glass not working", null], ["glass doesn't work", null], ["le verre ne marche plus", null], ["je ne veux pas de verre sur ce site", "exclude, off"], ["je ne veux plus de verre sur ce site", "exclude, off"], ["no more glass here", "exclude, off"], ["sans verre sur ce site", "exclude, off"]]);
                corpus("a question asks the status", [["pourquoi le verre ne marche pas", "status"], ["pourquoi pas de verre sur ce site", "status"], ["why is there no glass on this site", "status"], ["why is the glass off", "status"], ["pourquoi ce site", null], ["désactive le verre pou", "off"]]);
                corpus("a word that is ours with nothing to act on", [["find on page", null], ["search on this site", null], ["zoom on page", null], ["site on", null], ["page not found", null], ["no page", null], ["not here", null], ["mettre en page", null]]);
                corpus("shortcuts: accents do not count", [["verre é", "exclude"], ["verre e", "exclude"]]);
                const notOurs = ["firefox", "settings", "réglages", "status", "list", "on", "off", "sync", "exclure", "page", "site web", "glassdoor", "verres", "gsettings", "opacity", "", "open settings", "firefox settings", "turn off wifi", "désactiver le bluetooth", "on off", "le site de la mairie", "settings page", "sync settings", "glass of water", "glasses", "transparent", "exclude this", "plus", "copied", "status bar", "remove pages from pdf", "supprimer le site des favoris", "rétablir les onglets", "coupe ongles", "on verra", "le verre ne marche pas"];
                corpus("not ours: no plugin object, or no intent", notOurs.map(q => [q, null]));
                root.daemon.calls = [];
                t.check("not ours: no items", notOurs.map(q => items(q).length).filter(n => n > 0), []);
                t.check("not ours: no site lookup", root.daemon.calls, []);

                // --- Opacity, status, sync, settings items -----------------------
                let it = items("verre 70")[0];
                t.check("an opacity value", [it.id, it.name, it.comment, it.bgCmd, it.bgValue], ["browserGlass:opacity:70", "Glass opacity 70%", "Now 85%", "opacity", 70]);
                t.check("100: no glass", items("glass 100")[0].comment, "Now 85% · No glass at 100%");
                SettingsData.setPluginSetting(root.pid, "opacityOverride", true);
                SettingsData.setPluginSetting(root.pid, "opacity", 60);
                t.check("more transparent: from the override", [items("plus transparent")[0].name, items("plus transparent")[0].comment, items("more opaque")[0].bgValue], ["Glass opacity 50%", "Now 60%", 70]);
                SettingsData.setPluginSetting(root.pid, "opacity", 95);
                t.check("more opaque at 95: 100, no glass", [items("moins transparent")[0].bgValue, items("moins transparent")[0].comment], [100, "Now 95% · No glass at 100%"]);
                SettingsData.setPluginSetting(root.pid, "opacityOverride", false);
                PluginService.setGlobalVar(root.pid, "status", {
                    "glass": {
                        "active": true,
                        "reason": "active",
                        "opacity": 0.8,
                        "opacity_source": "dms"
                    },
                    "browsers": [{
                            "family": "firefox",
                            "restart_needed": true
                        }, {
                            "family": "chromium",
                            "restart_needed": false
                        }]
                });
                PluginService.setGlobalVar(root.pid, "glassActive", true);
                t.check("opacity without the override: the status", items("verre 70")[0].comment, "Now 80%");
                const dmsItem = items("glass default")[0];
                t.check("the DMS opacity item", [dmsItem.name, dmsItem.comment, dmsItem.bgValue], ["Glass opacity from DMS", "Opacity 80%, from the DMS window rules", "default"]);
                t.check("status: its headline, opacity and the browsers to restart", items("glass status")[0].comment, "Glass is on · Opacity 80%, from the DMS window rules · Restart " + Logic.familyNames([{
                        "family": "firefox"
                    }])[0] + " to see the change");
                const dmsComment = glass => {
                    PluginService.setGlobalVar(root.pid, "status", {
                        "glass": glass
                    });
                    return items("glass default")[0].comment;
                };
                t.check("the DMS opacity item under the override: what DMS gives, else the opacity now", [dmsComment({
                            "opacity": 0.2,
                            "opacity_source": "override",
                            "dms_opacity": 0.75
                        }), dmsComment({
                            "opacity": 0.2,
                            "opacity_source": "override"
                        })], ["Opacity 75%, from the DMS window rules", "Now 20%"]);
                // DMS windows opaque: the default item and the status give the plugin's own opacity
                SettingsData.setPluginSetting(root.pid, "opacity", 85);
                t.check("DMS at 100%: the default item gives Browser Glass's own opacity", dmsComment({
                        "opacity": 0.85,
                        "opacity_source": "default",
                        "dms_opacity": 1
                    }), "Opacity 85% (Browser Glass default)");
                t.check("and the status says so", items("glass status")[0].comment, "Glass is on · Opacity 85% (Browser Glass default)");
                root.daemon.calls = [];
                ["glass off", "verre 70", "glass sync", "glass status", "glass settings", "exclure le lien copié", "opacité du verre", "verre par défaut"].forEach(q => root.launcher.executeItem(items(q)[0]));
                t.check("running them: by name, the opacity with its value", root.daemon.calls, [["glassCommand", "off"], ["glassCommand", "opacity 70"], ["glassCommand", "sync"], ["glassCommand", "status"], ["glassCommand", "settings"], ["glassCommand", "clipboard"], ["glassCommand", "opacity"], ["glassCommand", "opacity default"]]);
                items("glass off here");
                t.check("a phrase about the site asks for it", root.daemon.calls.filter(c => c[0] === "siteFor").length, 1);

                // --- parseCommand: the IPC and the items' names --------------------
                const parsed = ["exclude", "fix", "blist", "unblist", "include", "opacity 70", "70", "70%", "opacity", "opacity 500", "5", "sync", "resync", "status", "settings", "clipboard", "nope", "", "on 70", "on off", "default", "opacity default", "on default"].map(x => {
                    const c = Launcher.parseCommand(x);
                    return c === null ? null : (c.value === null ? c.cmd : c.cmd + " " + c.value);
                });
                t.check("parseCommand", parsed, ["exclude", "exclude", "exclude", "include", "include", "opacity 70", "opacity 70", "opacity 70", "opacity", "opacity 100", "opacity 20", "sync", "sync", "status", "settings", "clipboard", null, null, null, null, "opacity default", "opacity default", null]);
            }
        },
        {
            "run": () => {
                // --- The current site (active-site answers) --------------------
                root.fresh([{
                        "domain": "github.io"
                    }, "example.org"]);
                root.daemon.site = fixture("companion");
                let list = items("gs");
                t.check("companion: the domain and its subdomains", list[2].comment, "proton.me — with its subdomains");
                t.check("not excluded yet", list[3].comment, "proton.me is not excluded");
                t.check("the item carries the site", list[2].bgSite, {
                    "host": "account.proton.me",
                    "domain": "proton.me",
                    "source": "companion",
                    "age": null
                });
                t.check("list count", list[4].comment, "Excluded: 2 sites");
                root.daemon.site = Object.assign({}, fixture("companion"), {
                    "provisional": true
                });
                list = items("gs");
                t.check("provisional: the domain shown, no site to act on (Enter runs by name)", [list[2].comment, list[2].bgSite, list[3].bgSite], ["proton.me — with its subdomains", null, null]);
                t.check("the launcher asks for a provisional answer", root.daemon.lastProvisional, true);
                root.daemon.site = fixture("session");
                list = items("gs");
                t.check("session: covered by github.io, include names that entry", [list[2].comment, list[3].comment], ["user.github.io is already excluded", "github.io is excluded"]);
                root.fresh(["https://account.proton.me/login"]);
                root.daemon.site = fixture("companion");
                list = items("gs");
                t.check("host-only exclusion: include names the host, not the domain", [list[2].comment, list[3].comment], ["proton.me — with its subdomains", "account.proton.me is excluded"]);
                root.fresh(["proton.me"]);
                root.daemon.site = fixture("companion");
                list = items("gs");
                t.check("domain exclusion: include names the domain", list[3].comment, "proton.me is excluded");
                root.fresh(["proton.me", "account.proton.me"]);
                root.daemon.site = fixture("companion");
                list = items("gs");
                t.check("two covering exclusions: include names both, as its toast", list[3].comment, "proton.me, account.proton.me is excluded");
                root.fresh([{
                        "domain": "github.io"
                    }, "example.org"]);
                for (const code of Logic.SITE_ERRORS) {
                    root.daemon.site = fixture(code);
                    const it = items("gs b")[0];
                    t.check("error " + code + ": the refusal shown, no site to act on", [it.comment === Launcher.launcherText(code), it.bgSite], [true, null]);
                }
                root.daemon.site = fixture("private");
                t.check("private window", items("gs fix")[0].comment, "Private window: site not detected");
                root.daemon.site = {
                    "error": "failed"
                };
                t.check("failed lookup", items("gs b")[0].comment, "Current site not found");

                // --- Running items ------------------------------------------------
                root.daemon.site = fixture("companion");
                root.daemon.calls = [];
                root.launcher.executeItem(items("gs b")[0]);
                t.check("exclude with the site shown", root.daemon.calls.filter(c => c[0] !== "siteFor"), [["launcherAction", {
                                "host": "account.proton.me",
                                "domain": "proton.me",
                                "source": "companion",
                                "age": null,
                                "kind": "exclude"
                            }]]);
                root.daemon.site = null;
                root.daemon.calls = [];
                root.launcher.executeItem(items("gs unblist")[0]);
                root.launcher.executeItem(items("gs off")[0]);
                root.launcher.executeItem(items("gs list")[0]);
                t.check("no site yet, off: by name (the daemon waits for the site)", root.daemon.calls.filter(c => c[0] !== "siteFor"), [["glassCommand", "include"], ["glassCommand", "off"], ["launcherAction", {
                                "host": "github.io",
                                "domain": "github.io",
                                "source": "list",
                                "age": null,
                                "kind": "list-remove"
                            }]]);
            }
        },
        {
            "run": () => {
                // --- The list ---------------------------------------------------------
                root.fresh([{
                        "domain": "proton.me"
                    }, {
                        "domain": "WWW.GitHub.com."
                    }, {
                        "domain": "proton.me"
                    }, {
                        "nodomain": 1
                    }]);
                let list = items("gs list");
                t.check("one row per excluded site, normalised (www. kept, as sync applies it), once", list.map(i => i.name), ["proton.me", "www.github.com"]);
                t.check("rows remove", list.map(i => [i.bgCmd, i.comment, i.id]), [["list-remove", "Enter: remove from the list", "browserGlass:list:proton.me"], ["list-remove", "Enter: remove from the list", "browserGlass:list:www.github.com"]]);
                t.check("rows ranked", list.map(i => i._preScored), [1000, 999]);
                t.check("a filter", items("glass list git").map(i => i.name), ["www.github.com"]);
                t.check("a filter matching nothing", items("gs list zzz"), []);
                t.check("one site: singular", Launcher.commandItems(Launcher.matchCommands("list"), {
                    "excludedSites": ["a.org"]
                })[0].comment, "Excluded: 1 site");
                root.fresh([]);
                list = items("gs list");
                t.check("empty list: one item that does nothing", list.map(i => [i.name, i.bgCmd, i.bgSite]), [["No excluded sites", "none", null]]);
                root.daemon.calls = [];
                root.launcher.executeItem(list[0]);
                t.check("running it asks nothing", root.daemon.calls, []);

                // --- French -----------------------------------------------------------
                I18n.registerPluginTranslations(root.pid, JSON.parse(t.readFile("translations/fr.json")));
                root.daemon.site = fixture("companion");
                list = items("gs");
                t.check("French names and comments", [list[0].name, list[2].name, list[2].comment, list[4].comment], ["Activer le verre", "Exclure le site courant", "proton.me — avec ses sous-domaines", "Aucun site exclu"]);
                t.check("French opacity", [items("verre 100")[0].name, items("verre 100")[0].comment], ["Opacité du verre 100\u00a0%", "Actuellement 85\u00a0% · Pas de verre à 100\u00a0%"]);
                I18n.unregisterPluginTranslations(root.pid);
            }
        },
        {
            "run": () => {
                // --- Domains, as browserglass.py normalize_domain() reads them ---
                const vectors = [["https://www.YouTube.com/", "www.youtube.com"], ["*.youtube.com", "youtube.com"], ["bücher.de", "xn--bcher-kva.de"], ["BÜCHER.de.", "xn--bcher-kva.de"], ["faß.de", "xn--fa-hia.de"], ["https://user:pw@Sub.Example.com:8080/path?q#f", "sub.example.com"], ["..example.org", "example.org"], ["*.*.x.org", "x.org"], ["münchen.bücher.de", "xn--mnchen-3ya.xn--bcher-kva.de"], ["ｅｘａｍｐｌｅ。ｃｏｍ", "example.com"], ["日本語。jp", "xn--wgv71a119e.jp"], ["президент.рф", "xn--d1abbgf6aiiy.xn--p1ai"], ["[::1]", ""], ["bad host", ""], ["a_b.com", ""], ["", ""], ["http://", ""], ["a".repeat(64) + ".com", ""], ["例え.テスト", "xn--r8jz45g.xn--zckzah"], ["ab--c.ü", "ab--c.xn--tda"], ["www.gov.uk", "www.gov.uk"], ["x.com/path", "x.com"], ["mañana.com", "xn--maana-pta.com"], ["ǅ.com", "xn--d-toa.com"], ["😀.com", "xn--e28h.com"]];
                t.check("normDomain matches normalize_domain", vectors.map(v => Logic.normDomain(v[0])), vectors.map(v => v[1]));
                t.check("an entry: {domain} or a string; nothing else", [Launcher.entryDomain({
                        "domain": "*.YouTube.com"
                    }), Launcher.entryDomain("https://www.youtube.com/watch?v=1"), Launcher.entryDomain(null), Launcher.entryDomain(7)], ["youtube.com", "www.youtube.com", "", ""]);
                const shaped = ["https://www.youtube.com/", {
                        "domain": "*.example.com"
                    }, "x.org"];
                const yt = {
                    "kind": "exclude",
                    "host": "www.youtube.com",
                    "domain": "www.youtube.com",
                    "source": "companion"
                };
                let p = Launcher.planAction(yt, shaped);
                t.check("exclude: a URL entry covers its host, no duplicate", [p.save, p.toasts.map(x => [x.text, x.textArg])], [null, [["%1 is already excluded", "www.youtube.com"]]]);
                p = Launcher.planAction(Object.assign({}, yt, {
                    "host": "mail.example.com",
                    "domain": "example.com"
                }), shaped);
                t.check("exclude: a *. entry covers the domain", p.save, null);
                p = Launcher.planAction(Object.assign({}, yt, {
                    "kind": "include"
                }), shaped);
                t.check("include removes a URL entry", p.save.value, [{
                        "domain": "*.example.com"
                    }, "x.org"]);
                p = Launcher.planAction(Object.assign({}, yt, {
                    "kind": "include",
                    "host": "a.example.com",
                    "domain": "example.com"
                }), shaped);
                t.check("include removes a *. entry", p.save.value, ["https://www.youtube.com/", "x.org"]);
                p = Launcher.planAction({
                    "kind": "list-remove",
                    "domain": "example.com",
                    "source": "list"
                }, shaped);
                t.check("list-remove of a *. entry", p.save.value, ["https://www.youtube.com/", "x.org"]);
                t.check("list shows the normalised names, each once", Launcher.listItems("", shaped.concat(["WWW.YouTube.com"])).map(i => i.name), ["www.youtube.com", "example.com", "x.org"]);

                // --- gs list past DMS's 10 items per plugin -------------------
                const many = [];
                for (let i = 0; i < 15; i++)
                    many.push("site" + (i < 10 ? "0" : "") + i + ".org");
                let list = Launcher.listItems("", many);
                t.check("15 sites: 9 and one 'more' item", [list.length, list.slice(0, 9).every(i => i.bgCmd === "list-remove"), list[9].bgCmd, list[9].bgSite, list[9].name, list[9].nameArg], [10, true, "none", null, "%1 more: type excluded sites <filter>", "6"]);
                t.check("it ranks last", list[9]._preScored < list[8]._preScored, true);
                t.check("10 sites: all shown", Launcher.listItems("", many.slice(0, 10)).map(i => i.bgCmd).indexOf("none"), -1);
                t.check("a filter narrows it", Launcher.listItems("site1", many).map(i => i.name), ["site10.org", "site11.org", "site12.org", "site13.org", "site14.org"]);
                t.check("translated", JSON.parse(t.readFile("translations/fr.json"))[Launcher.launcherText("listMore")] !== undefined, true);

                // --- The plugin view: bare command words -----------------------
                const dms = "performSearch@file:///usr/share/quickshell/dms/Modals/DLauncherV2/Controller.qml:1436\n";
                t.check("fromPluginView", [Launcher.fromPluginView("getItems@file:///p/BrowserGlassLauncher.qml:40\n" + dms), Launcher.fromPluginView("getItems@x:1\n_performPluginPhase@file:///d/Controller.qml:900\n" + dms), Launcher.fromPluginView("getItems@x:1\n_refreshPluginResults@file:///d/Controller.qml:9\n"), Launcher.fromPluginView("performSearch@file:///other/Thing.qml:3\n"), Launcher.fromPluginView(undefined)], [true, false, false, false, false]);
                t.check("queryFor: bare words in the plugin view only", [ask("on", true), ask("", true).split(", ").length, ask(" list x", true), ask("70", true), ask("on"), ask(""), ask("gs off", true)], ["on", 10, "list:x", "opacity 70", null, null, "off"]);
                t.check("queryFor: phrases in the plugin view", [ask("switch off", true), ask("make it 70", true), ask("rends 70", true), ask("switch off")], ["off", "opacity 70", "opacity 70", null]);
                root.fresh(["a.org"]);
                const c = controller.createObject(root);
                t.check("Browse view, empty query: the commands", c.performSearch(root.launcher, "").map(i => i.bgCmd), root.every);
                t.check("Browse view: bare words", [c.performSearch(root.launcher, "on").map(i => i.bgCmd), c.performSearch(root.launcher, "list").map(i => i.name), c.performSearch(root.launcher, "gs of").map(i => i.bgCmd)], [["on"], ["a.org"], ["off"]]);
                t.check("Browse view: phrases without a glass word", [c.performSearch(root.launcher, "switch off").map(i => i.bgCmd), c.performSearch(root.launcher, "make it 70").map(i => i.bgValue)], [["off"], [70]]);
                t.check("global empty query (home page): nothing", [c._performPluginPhase(root.launcher, "").length, c._performPluginPhase(root.launcher, "on").length], [0, 0]);
                t.check("a typed global query: prefix only", [c._pluginQueryItems(root.launcher, "on").length, c._pluginQueryItems(root.launcher, "gs on").map(i => i.bgCmd)], [0, ["on"]]);
                t.check("called directly: prefix only", [items("").length, items("on").length], [0, 0]);
                // DMS caps a plugin at 10 items in the global search only
                root.fresh(many);
                t.check("plugin view, 15 sites: all 15", [c.performSearch(root.launcher, "list").length, c.performSearch(root.launcher, "gs list").filter(i => i.bgCmd === "list-remove").length], [15, 15]);
                t.check("global search, 15 sites: 9 and 'more'", c._pluginQueryItems(root.launcher, "gs list").map(i => i.bgCmd).filter(x => x === "none").length, 1);
                c.destroy();
            }
        },
        {
            "run": () => {
                // --- Plans: what an action saves and toasts -------------------------
                const site = {
                    "kind": "exclude",
                    "host": "account.proton.me",
                    "domain": "proton.me",
                    "source": "companion",
                    "age": null
                };
                let p = Launcher.planAction(site, []);
                t.check("exclude saves the domain", p.save, {
                    "key": "excludedSites",
                    "value": [{
                            "domain": "proton.me"
                        }]
                });
                t.check("and waits for its sync", [p.toasts, p.pending.kind, p.pending.domain, p.reopen], [[], "exclude", "proton.me", false]);
                const kept = [{
                        "domain": "x.org"
                    }];
                Launcher.planAction(site, kept);
                t.check("the list given is not mutated", kept, [{
                        "domain": "x.org"
                    }]);
                p = Launcher.planAction(site, ["Proton.me."]);
                t.check("already covered: no save, one toast", [p.save, p.toasts.map(x => [x.level, x.text, x.textArg])], [null, [["info", "%1 is already excluded", "proton.me"]]]);
                p = Launcher.planAction(site, ["www.proton.me"]);
                t.check("a www. entry covers that host only, as sync applies it", p.save.value, ["www.proton.me", {
                        "domain": "proton.me"
                    }]);
                p = Launcher.planAction(Object.assign({}, site, {
                    "host": "www.gov.uk",
                    "domain": "www.gov.uk"
                }), []);
                t.check("exclude of www.gov.uk saves www.gov.uk, never the public suffix gov.uk", [p.save.value, p.pending.domain], [[{
                            "domain": "www.gov.uk"
                        }], "www.gov.uk"]);
                p = Launcher.planAction(Object.assign({}, site, {
                    "kind": "include",
                    "host": "example.com",
                    "domain": "example.com"
                }), [{
                        "domain": "www.example.com"
                    }]);
                t.check("include: a www. entry does not cover the bare domain", p.save, null);
                p = Launcher.planAction(Object.assign({}, site, {
                    "domain": "user.github.io"
                }), [{
                        "domain": "github.io"
                    }]);
                t.check("covered by a parent domain", p.save, null);
                p = Launcher.planAction(Object.assign({}, site, {
                    "kind": "include"
                }), [{
                        "domain": "proton.me"
                    }, {
                        "domain": "account.proton.me"
                    }, {
                        "domain": "x.org"
                    }]);
                t.check("include drops every covering entry", p.save.value, [{
                        "domain": "x.org"
                    }]);
                t.check("and waits for its sync, naming the entries removed", [p.pending.kind, p.pending.domain], ["include", "proton.me, account.proton.me"]);
                p = Launcher.planAction(Object.assign({}, site, {
                    "kind": "include"
                }), ["https://account.proton.me/", "x.org"]);
                t.check("include of a host-only exclusion names the host", [p.save.value, p.pending.domain], [["x.org"], "account.proton.me"]);
                t.check("its toast too", Launcher.toastFor(p.pending, Logic.parseSync('{"glass":true,"live":{"hosts":1,"acked":1}}', 0), true).textArg, "account.proton.me");
                p = Launcher.planAction(Object.assign({}, site, {
                    "kind": "include"
                }), ["proton.me"]);
                t.check("include of a domain exclusion names the domain", p.pending.domain, "proton.me");
                p = Launcher.planAction(Object.assign({}, site, {
                    "kind": "include"
                }), [{
                        "domain": "mail.proton.me"
                    }]);
                t.check("include of a site not excluded", [p.save, p.toasts.map(x => x.text)], [null, ["%1 is not excluded"]]);
                p = Launcher.planAction({
                    "kind": "list-remove",
                    "domain": "proton.me",
                    "source": "list"
                }, [{
                        "domain": "proton.me"
                    }, {
                        "domain": "mail.proton.me"
                    }]);
                t.check("list-remove drops that entry only, then reopens the list", [p.save.value, p.reopen], [[{
                            "domain": "mail.proton.me"
                        }], true]);
                t.check("on and off", [Launcher.planAction({
                        "kind": "on"
                    }, []).save, Launcher.planAction({
                        "kind": "off"
                    }, []).save], [{
                        "key": "glassEnabled",
                        "value": true
                    }, {
                        "key": "glassEnabled",
                        "value": false
                    }]);
                // Refusals: warnings, no save
                const refusals = Logic.SITE_ERRORS.concat(["failed", "new_code"]).map(code => Launcher.planAction(Object.assign({
                        "kind": "exclude"
                    }, fixture(code === "failed" || code === "new_code" ? "private" : code), code === "failed" || code === "new_code" ? {
                        "error": code
                    } : {}), []));
                t.check("refusals: no save", refusals.every(r => r.save === null && r.pending === null), true);
                t.check("refusals: one warning each", refusals.map(r => r.toasts.map(x => x.level)), Logic.SITE_ERRORS.concat(["failed", "new_code"]).map(() => ["warning"]));
                t.check("refusal texts", refusals.map(r => r.toasts[0].text), ["No browser in the foreground", "Private window: site not detected", "Not a web page", "Browser session unreadable", "Current tab uncertain", "Address not supported", "Restart the browser once more", "Current site not found", "Current site not found"]);
                t.check("a failure says to try again", [refusals[7].toasts[0].details, refusals[7].toasts[0].detailsTr], ["try again in a few seconds", true]);

                // --- The toast once the sync is done --------------------------------
                const live = Logic.parseSync('{"glass":true,"live":{"hosts":1,"acked":1}}', 0);
                const notLive = Logic.parseSync('{"glass":true,"live":{"hosts":1,"acked":0}}', 0);
                const ex = Launcher.planAction(site, []).pending;
                t.check("live: excluded", Launcher.toastFor(ex, live, true).text, "%1 excluded");
                t.check("live control off: after a restart", Launcher.toastFor(ex, live, false).text, "%1 excluded — applies after a restart");
                t.check("no add-on acknowledged: after a restart", Launcher.toastFor(ex, notLive, true).text, "%1 excluded — applies after a restart");
                t.check("a failed sync: no toast (its error shows)", Launcher.toastFor(ex, Logic.parseSync("", 1), true), null);
                const dmsToast = Launcher.toastFor({
                    "kind": "opacity",
                    "value": "default"
                }, Logic.parseSync('{"glass":true,"opacity":0.75}', 0), true);
                t.check("the DMS opacity toast: the opacity the sync gave", [dmsToast.text, dmsToast.details, dmsToast.detailsArg], ["Glass opacity from DMS", "Now %1%", "75"]);
                const sess = Launcher.planAction(Object.assign({}, site, {
                    "source": "session",
                    "age": 42.4
                }), []).pending;
                const st = Launcher.toastFor(sess, live, true);
                t.check("session: never live, its age mentioned", [st.text, st.details, st.detailsTr, st.detailsArg], ["%1 excluded — applies after a restart", "from the session saved %1 ago", true, "42 s"]);
                const fresh = Launcher.toastFor(Launcher.planAction(Object.assign({}, site, {
                    "source": "session",
                    "age": 3.4
                }), []).pending, live, true);
                t.check("a recent session: no mention", fresh.details, "");
                const inc = Launcher.planAction(Object.assign({}, site, {
                    "kind": "include"
                }), ["proton.me"]).pending;
                t.check("include toasts", [Launcher.toastFor(inc, live, true).text, Launcher.toastFor(inc, notLive, true).text], ["%1 back under glass", "%1 back under glass — applies after a restart"]);
                const rm = Launcher.planAction({
                    "kind": "list-remove",
                    "domain": "proton.me",
                    "source": "list"
                }, ["proton.me"]).pending;
                t.check("list-remove applies live too", Launcher.toastFor(rm, live, true).text, "%1 back under glass");
                t.check("glass on and off", [Launcher.toastFor(Launcher.planAction({
                        "kind": "on"
                    }, []).pending, notLive, true).text, Launcher.toastFor(Launcher.planAction({
                        "kind": "off"
                    }, []).pending, notLive, true).text], ["Glass on", "Glass off"]);
                const blurOff = Logic.parseSync('{"glass":false,"reason":"blur_disabled","live":{"hosts":0,"acked":0}}', 0);
                const onBlocked = Launcher.toastFor(Launcher.planAction({
                    "kind": "on"
                }, []).pending, blurOff, true);
                t.check("glass on while the sync says glass is off: a warning saying why", [onBlocked.level, onBlocked.text, onBlocked.details, onBlocked.detailsTr], ["warning", "Glass on, but not shown", "DMS blur is off", true]);
                t.check("glass off while glass is off: the plain toast", Launcher.toastFor(Launcher.planAction({
                    "kind": "off"
                }, []).pending, blurOff, true).text, "Glass off");
                t.check("the warning is translated", Object.keys(JSON.parse(t.readFile("translations/fr.json"))).indexOf("Glass on, but not shown") >= 0, true);
                t.check("a site action after a restart replaces the restart toast; live, or glass on/off, does not", [Launcher.replacesRestartToast(Launcher.toastFor(ex, notLive, true)), Launcher.replacesRestartToast(Launcher.toastFor(inc, notLive, true)), Launcher.replacesRestartToast(Launcher.toastFor(ex, live, true)), Launcher.replacesRestartToast(Launcher.toastFor(inc, live, true)), Launcher.replacesRestartToast(Launcher.toastFor(Launcher.planAction({
                        "kind": "on"
                    }, []).pending, notLive, true)), Launcher.replacesRestartToast(null)], [true, true, false, false, false, false]);
                t.check("every launcher text is translated", Object.keys(JSON.parse(t.readFile("translations/fr.json"))).indexOf(Launcher.launcherText("excludedRestart")) >= 0, true);
                root.launcher.destroy();
                root.daemon.destroy();
            }
        }
    ])
}
