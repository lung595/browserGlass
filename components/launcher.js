.pragma library
.import "logic.js" as Logic

// browserGlass launcher logic: pure functions, no QML object, no I/O.
// BrowserGlassLauncher.qml builds its items with them, and the daemon
// (BrowserGlassDaemon.qml launcherAction, glassCommand) decides with them
// what a command saves and which toasts it shows. The QML tests import this
// file directly. Every function returns new values and never mutates its
// arguments.
//
// The launcher runs without a trigger (the daemon saves noTrigger: true):
// DMS hands getItems() the raw query, on every key, for every search. The
// plugin reads it as a phrase in French or English (accents, case and
// punctuation do not count) and answers only when the phrase names both
// something of the plugin (an object) and what to do with it (an intent);
// any other query gets [] at once (interpret()).
//
//   objects   verre vitre glass gs browserglass blur flou transparence
//             transparency transparent opacité opacity opaque | site page
//             onglet tab domaine domain website, ici here (the current
//             site) | sites pages websites (the excluded ones) | lien link
//             url presse-papier clipboard copie copied (the copied address)
//   on        activer active allume remets réactive rétablir restore
//             enable reenable; on mets mettre put back start add ajoute
//             only with a glass word or a list word ("find on page": [])
//   off       off désactiver désactive coupe enlève retire supprime éteins
//             disable remove
//   exclude   exclure bloque block exclude ignore skip (fix)
//   include   inclure inclus débloque unblock allow autoriser unexclude
//   list      liste list excluded exclusions noire blacklist; exclus
//             bloqués blocked blacklisted are exclude too: they list after
//             a "sites" word. blacklist is exclude and the sites as well:
//             "show the blacklist", "blacklist this site", "remove this
//             site from the blacklist" (include)
//   show      voir affiche montre show display ouvre open: asks nothing
//             itself, but counts as a word ("voir les exclusions")
//   status    état statut status info | sync  sync resync synchroniser
//             refresh actualiser | settings  réglages paramètres
//             préférences options config configure
//   why       pourquoi why: a question, the status only, whatever else it
//             names ("pourquoi pas de verre ici", "why is the glass off")
//   not       ne n't pas no not sans without jamais never aucun stop
//   more      more augmente increase raise monte | less  moins less baisse
//             diminue decrease lower réduis reduce | plus: more with a
//             quality word or a number, else "no more" (plus de verre)
//   default   défaut default dms auto reset réinitialiser: the opacity of
//             DMS (the override off)
// Ignored: le la les l' de du des d' un une au aux en sur sous dans pour
// par avec ce cet cette ces the a an this that to at by of in into from
// under with for please stp svp browser navigateur turn web internet now
// again encore aussi also too toujours always complètement completely
// définitivement partout everywhere current actuel cours effet effect %,
// percent, pourcent, (pour) cent.
//
// A phrase is ours only with an object and an intent (two meaningful words
// or more). It is not ours when the word right after an on, off, exclude
// or include intent, or right after a glass or site word, is unknown and 3
// letters or more ("disable javascript on this site", "glass off for
// youtube", "désactive le verre sur github", "remove page numbers"); a
// glass word that comes first is a shortcut and may be followed by
// anything ("glass switch off").
//
// The commands a phrase gives, best first (at most one of each):
//   opacity    a number with a glass word ("verre 70", "glass 70 %"); with
//              a transparency word the number is the transparency
//              ("transparence 30" is opacity 70). A sign, or more/less,
//              makes it a change ("glass +10", "increase opacity by 20" is
//              +20); more/less with a quality word alone is 10: "plus
//              transparent", "moins opaque" -10; "plus opaque", "moins
//              transparent" +10. Kept within 20..100. Next to another
//              intent a number counts only with "%" or next to the glass
//              word, never before an unknown word ("glass off for 5
//              minutes" is off)
//              The default word instead of a number: "default" ("glass
//              default", "opacité par défaut", "reset opacity")
//   clipboard  the copied address with exclude ("exclure le lien copié"),
//              or with off and a glass word
//   list       the excluded sites, when no word before the last list word
//              asks to act: a list word with an object ("liste des
//              exclusions", "excluded site", "verre liste"), or exclus,
//              blocked after a "sites" word ("sites exclus", "blocked
//              sites"). The words after it (or after the site word right
//              after it) filter them, glass words and ignored words left
//              out: "excluded sites git"
//   exclude    the site with off or exclude ("désactive le verre sur ce
//              site", "pas de verre ici", "glass off here"); on and a list
//              word with the site ("mets ce site dans les exclusions")
//   include    the site with on or include ("remettre site", "put this
//              site back under glass", "réactive le verre ici"); off and a
//              list word with the site ("retire ce site des exclusions").
//              Both need the site, here, or a plural with a list word:
//              "remove pages from pdf", "rétablir les onglets" are not ours
//   on, off, exclude, include, status, sync, settings   with a glass word
//   opacity    (no value) "opacité du verre": two glass words
//   list       after any other command, when a list word is there
// "not" turns on into off and exclude into include (and back); alone it is
// off when it takes an object ("no glass on this site", "pas de verre
// ici", "no more glass"), and not ours when it takes a verb ("le verre ne
// marche pas", "glass not working"). The last word may be cut short while
// typed ("exclure si" is exclude site; after a number only a % word: "verre
// 70 pou", but "verre de 25 cl" is not ours); a word of 5 or more letters
// may have one typo (a letter added, removed, changed, or two neighbour
// letters swapped: "exlure", "exculre"), unless it is a common word
// (NEVER_FUZZ: "titre", "class", "verra") or the plural of one of ours
// ("verres", "onglets"). One word is never enough: "opacity", "verres" or
// "page" alone get [].
//
// Shortcuts: a query whose first word is "glass", "gs", "verre", "vitre"
// or "browser glass" (parseQuery()) answers its second word as a command
// name, cut short or not, when nothing follows it: "verre" alone lists the
// ten commands, "gs b" is exclude (old name blist), "gs o" on, off and
// opacity, "gs list [filter]" the excluded sites. Anything else after it is
// read as a phrase. In DMS's plugin view (the Browse entry of Browser
// Glass, the Plugins tab: fromPluginView()) the bare words work too, as if
// "glass" came first, and "" lists the commands.
//
// Texts are source strings for I18n.trFor (launcherText()); an item or a
// toast with a textArg/nameArg/commentArg/detailsArg fills "%1" with it.
//
// Item (what getItems() returns, DMS launcher shape plus bg* fields):
//   {id, name, comment, icon, keywords, _preScored, nameTr, nameArg,
//    commentArg, commentMore, bgCmd, bgValue, bgSite}
//   commentMore  more [text, arg] parts the launcher adds to the comment
//   bgCmd   a COMMANDS name, "list-remove" or "none"
//   bgValue the opacity an opacity item sets, "default" for DMS's (the
//           override off), null: open its settings
//   bgSite  the current site the item showed ({host, domain, source, age}),
//           null until it is known, or while it is provisional (the item
//           then runs by name and the daemon asks for the site again)
// Site (browserglass.py active-site --json, logic.js parseActiveSite()):
//   {host, domain, source: "companion" | "session", age: seconds | null}
//   or {error: SITE_ERRORS code, or "failed"}; the daemon's siteFor(true)
//   adds provisional: true to an older answer it shows while it asks again
// Action (launcherAction(a)): {kind: "on" | "off" | "exclude" | "include" |
//   "list-remove", domain, host, source, age, error}

// How long a current-site answer is reused, and how long an action waits
// for one before it gives up (ms)
var SITE_CACHE_MS = 3000;
var SITE_WAIT_MS = 2000;
// A site read from the session file older than this is mentioned (s)
var SESSION_AGE_NOTE_S = 10;
// What the launcher reopens on after a site is removed from the list
var LIST_QUERY = "glass list";
// DMS shows at most this many items of a plugin for a typed query
// (DLauncherV2 Controller _pluginQueryItems maxPerPlugin): a longer list
// shows one less and an item that tells how to reach the rest
var LIST_MAX = 10;
// The opacity slider's range (BrowserGlassSettings), and the step of "more
// transparent" or "more opaque"
var OPACITY_MIN = 20;
var OPACITY_MAX = 100;
var OPACITY_STEP = 10;

// Most useful first: "glass" alone lists them in this order
var COMMANDS = [
    {"cmd": "on", "alias": [], "icon": "material:blur_on"},
    {"cmd": "off", "alias": [], "icon": "material:blur_off"},
    {"cmd": "exclude", "alias": ["blist", "fix"], "icon": "material:block"},
    {"cmd": "include", "alias": ["unblist"], "icon": "material:undo"},
    {"cmd": "list", "alias": [], "icon": "material:list"},
    {"cmd": "opacity", "alias": [], "icon": "material:opacity"},
    {"cmd": "clipboard", "alias": [], "icon": "material:content_paste"},
    {"cmd": "status", "alias": [], "icon": "material:info"},
    {"cmd": "sync", "alias": ["resync"], "icon": "material:sync"},
    {"cmd": "settings", "alias": [], "icon": "material:settings"}
];

// active-site error codes (contract spec "active_site")
var SITE_ERRORS = ["no_browser", "private", "not_web", "no_session", "ambiguous", "unsupported", "outdated"];

// The words of a phrase (accents removed) and their tags: objects (glass,
// site, sites, clip; here is the site only with a glass word or exclude or
// include), intents (put is on only with a glass word or a list word: "on"
// is also a preposition), and the quality of an opacity word (transp makes
// "more" lower the opacity, opaque raises it)
var LEXICON = [
    ["glass", "verre vitre glass gs browserglass blur flou"],
    ["glass opacity transp", "transparence transparency transparent transparente"],
    ["glass opacity opaque", "opacite opacity opaque"],
    ["site", "site page onglet tab domaine domain website"],
    ["here", "ici here"],
    ["sites", "sites pages websites noire"],
    ["clip", "lien link url clipboard presse-papier presse-papiers papier copie copied"],
    ["on", "activer active activate enable allume allumer remettre remets remettez reactiver reactive reactivate reenable retablir retablis restore"],
    ["put", "on mets mettre mettez put back start add ajoute ajouter ajoutez"],
    ["off", "off desactiver desactive deactivate disable coupe couper enleve enlever retire retirer supprime supprimer remove eteins eteindre eteignez"],
    ["exclude", "exclure exclue exclut exclude excluding bloque bloquer block blist fix ignore ignorer skip"],
    ["exclude list", "exclus bloques blocked blacklisted"],
    ["sites list exclude", "blacklist"],
    ["include", "inclure inclus inclue include unblist unexclude debloque debloquer unblock allow autoriser"],
    ["list", "liste lister list excluded exclues"],
    ["sites list", "exclusions exclusion"],
    ["show", "voir affiche afficher montre montrer show display ouvre ouvrir open"],
    ["status", "etat statut status info infos"],
    ["why", "pourquoi why"],
    ["sync", "sync resync synchroniser synchronise synchronize synchro resynchroniser resynchronise refresh rafraichir actualiser actualise"],
    ["settings", "reglages reglage parametres parametre preferences preference options option settings setting config configure configurer configuration"],
    ["not", "ne n pas no not sans without jamais never aucun aucune stop"],
    ["more", "more augmente augmenter increase raise monte monter"],
    ["more plus", "plus"],
    ["default", "defaut default dms auto reset reinitialiser reinitialise"],
    ["less", "moins less baisse baisser diminue diminuer decrease lower reduis reduire reduce"],
    ["stop pct", "% percent pourcent pourcents cent"],
    ["stop", "le la les l de du des d un une au aux en sur sous dans pour par avec ce cet cette ces the a an this that to at by of in into from under with for please pls stp svp merci browser navigateur turn web internet now maintenant again encore aussi also too toujours always completement completely definitivement partout everywhere current actuel actuelle courant courante cours effet effect peu"]
];
var LEX = _lexicon(LEXICON);
var LEX_KEYS = Object.keys(LEX);
// A word of 5 letters or more may be one typo away from one of ours (4
// letters or more), never from a negation or a stop word, and never when
// it is a common word one letter away from ours (NEVER_FUZZ)
var TYPO_KEYS = LEX_KEYS.filter(function (k) {
    return k.length >= 4 && LEX[k].indexOf("not") < 0 && LEX[k][0] !== "stop";
});
var OBJECT_TYPO_KEYS = TYPO_KEYS.filter(function (k) {
    return _hasObject(LEX[k]);
});
var NEVER_FUZZ = _set("there where class grass gloss titre terre vivre plage suite paper unlock clock remote black power lettre listen unable statue sides couple verte litre serre spite flour verra ongles");
// Every start (2 letters or more) of an object word: a last word cut short
// that starts none of them is no object (one lookup per query)
var OBJECT_PREFIX = _prefixes(LEX_KEYS.filter(function (k) {
    return _hasObject(LEX[k]);
}));
// The same for every word: a last word cut short that starts none of them
// is an unknown word already ("glass off for youtube")
var LEX_PREFIX = _prefixes(LEX_KEYS);
// The same for the % words: a last word cut short right after a number
// must start one ("verre 70 pou"), else the number is no opacity ("verre de
// 25 cl")
var PCT_PREFIX = _prefixes(LEX_KEYS.filter(function (k) {
    return LEX[k].indexOf("pct") >= 0;
}));
var ACTS = ["on", "put", "off", "exclude", "include"];
var INTENTS = ["on", "put", "off", "exclude", "include", "status", "sync", "settings"];
var SITE_TAGS = ["site", "sites"];
var OBJECT_TAGS = ["glass", "site", "sites"];
// A negation, and the words it may take before its object ("pas de
// verre", "ne mets plus de verre", "no more glass")
var NOT_TAGS = ["not", "more"];
var NUMBER_TAGS = ["number"];

// Compiled once: getItems() runs on every key of every search
var QUERY_RX = /^\s*(?:glass|gs|verre|vitre|browser\s*glass)(?:\s+([\s\S]*))?$/i;
var SPACE_RX = /\s/;
var LEAD_SPACE_RX = /^\s+/;
var TRAIL_SPACE_RX = /\s$/;
var WORDS_RX = /\s+/;
var MARKS_RX = /[\u0300-\u036f]/g;
var NT_RX = /n['\u2019]t\b/g;
var SIGN_RX = /(^|\s)([+-])\s*\d/;
var SEPARATORS_RX = /[^a-z0-9.%\-]+/;
var EDGES_RX = /^[.\-]+|[.\-]+$/g;
var VALUE_RX = /^\d{1,3}%?$/;
var STACK_SEARCH_RX = /(^|\n)performSearch@[^\n]*Controller\.qml:/;
var STACK_PHASE_RX = /(^|\n)(_performPluginPhase|_pluginQueryItems|_refreshPluginResults)@/;

// The source strings of the launcher, its toasts and refusals
function launcherText(key) {
    switch (key) {
    case "on":
        return "Glass on";
    case "off":
        return "Glass off";
    case "onItem":
        return "Turn the glass on";
    case "offItem":
        return "Turn the glass off";
    case "onNotShown":
        return "Glass on, but not shown";
    case "isOn":
        return "Glass is on";
    case "isOff":
        return "Glass is off";
    case "exclude":
        return "Exclude the current site";
    case "include":
        return "Put the current site back under glass";
    case "list":
        return "Excluded sites";
    case "opacity":
        return "Glass opacity";
    case "opacitySet":
        return "Glass opacity %1%";
    case "opacityNow":
        return "Now %1%";
    case "opacityDefault":
        return "Glass opacity from DMS";
    case "opacityHint":
        return "Now %1% — Enter: open the opacity settings, or type a value such as glass 70";
    case "noGlass":
        return "No glass at 100%";
    case "clipboard":
        return "Exclude copied URL";
    case "clipboardHint":
        return "The site of the copied URL, with its subdomains";
    case "status":
        return "Glass status";
    case "noStatus":
        return "No status yet";
    case "opacityOverride":
        return "Opacity %1%, set by the override";
    case "opacityForced":
        return "Opacity %1%, forced";
    case "opacityDms":
        return "Opacity %1%, from the DMS window rules";
    case "opacityOwn":
        return "Opacity %1% (Browser Glass default)";
    case "restart":
        return "Restart %1 to see the change";
    case "sync":
        return "Sync";
    case "syncHint":
        return "Apply the settings to the browsers now";
    case "synced":
        return "Browser Glass synced";
    case "settings":
        return "Browser Glass settings";
    case "settingsHint":
        return "Open the plugin's settings page";
    case "finding":
        return "Finding the current site…";
    case "withSubdomains":
        return "%1 — with its subdomains";
    case "isExcluded":
        return "%1 is excluded";
    case "alreadyExcluded":
        return "%1 is already excluded";
    case "notExcluded":
        return "%1 is not excluded";
    case "count0":
        return "No excluded sites";
    case "count1":
        return "Excluded: 1 site";
    case "countN":
        return "Excluded: %1 sites";
    case "removeHint":
        return "Enter: remove from the list";
    case "listMore":
        return "%1 more: type excluded sites <filter>";
    case "excluded":
        return "%1 excluded";
    case "excludedRestart":
        return "%1 excluded — applies after a restart";
    case "included":
        return "%1 back under glass";
    case "includedRestart":
        return "%1 back under glass — applies after a restart";
    case "sessionAge":
        return "from the session saved %1 ago";
    case "no_browser":
        return "No browser in the foreground";
    case "private":
        return "Private window: site not detected";
    case "not_web":
        return "Not a web page";
    case "no_session":
        return "Browser session unreadable";
    case "ambiguous":
        return "Current tab uncertain";
    case "unsupported":
        return "Address not supported";
    case "outdated":
        return "Restart the browser once more";
    case "retry":
        return "try again in a few seconds";
    default:
        return "Current site not found";
    }
}

// ---------------------------------------------------------------------------
// Query
// ---------------------------------------------------------------------------

// {word, rest} when the first word of `text` is "glass", "gs", "verre",
// "vitre" or "browser glass" (any case), else null: "gsettings", "glassy",
// "verres", "list" and "" are not ours. word is the command word, lowercase
// and without accents ("" when there is none); rest is the text after it.
function parseQuery(text) {
    var m = QUERY_RX.exec(String(text === undefined || text === null ? "" : text));
    if (!m)
        return null;
    var after = (m[1] || "").trim();
    var cut = after.search(SPACE_RX);
    var word = _fold(cut < 0 ? after : after.slice(0, cut));
    var rest = cut < 0 ? "" : after.slice(cut).trim();
    return {"word": word, "rest": rest};
}

// The commands a word stands for: all for "", else those whose name or
// alias starts with it ("o" -> on, off, opacity; "f" -> exclude)
function matchCommands(word) {
    var w = String(word || "").toLowerCase();
    return COMMANDS.filter(function (c) {
        return !w || c.cmd.indexOf(w) === 0 || c.alias.some(function (a) {
            return a.indexOf(w) === 0;
        });
    });
}

// The one command a word names (`glass "blist"`): an exact name or alias,
// or a prefix only one command has; "" otherwise
function commandOf(word) {
    var w = String(word || "").trim().toLowerCase();
    if (!w)
        return "";
    for (var i = 0; i < COMMANDS.length; i++) {
        if (COMMANDS[i].cmd === w || COMMANDS[i].alias.indexOf(w) >= 0)
            return COMMANDS[i].cmd;
    }
    var found = matchCommands(w);
    return found.length === 1 ? found[0].cmd : "";
}

function clampOpacity(n) {
    return Math.min(OPACITY_MAX, Math.max(OPACITY_MIN, Math.round(n)));
}

// The command of an item or of the IPC (`glass "exclude"`, `glass "opacity
// 70"`, `glass "70"`, `glass "default"`): {cmd, value} (value: the opacity,
// "default", else null), or null when it names none
function parseCommand(text) {
    var words = String(text === undefined || text === null ? "" : text).trim().toLowerCase().split(WORDS_RX);
    var value = null;
    var last = words[words.length - 1];
    if (last === "default" || VALUE_RX.test(last)) {
        words.pop();
        value = last === "default" ? "default" : clampOpacity(parseInt(last, 10));
        if (words.length === 0)
            return {"cmd": "opacity", "value": value};
    }
    var cmd = words.length === 1 ? commandOf(words[0]) : "";
    if (!cmd || (value !== null && cmd !== "opacity"))
        return null;
    return {"cmd": cmd, "value": value};
}

function _lexicon(groups) {
    var lex = Object.create(null);
    for (var i = 0; i < groups.length; i++) {
        var tags = groups[i][0].split(" ");
        var words = groups[i][1].split(" ");
        for (var j = 0; j < words.length; j++)
            lex[words[j]] = (lex[words[j]] || []).concat(tags);
    }
    return lex;
}

function _set(text) {
    var set = Object.create(null);
    var words = text.split(" ");
    for (var i = 0; i < words.length; i++)
        set[words[i]] = true;
    return set;
}

function _prefixes(keys) {
    var set = Object.create(null);
    for (var i = 0; i < keys.length; i++) {
        for (var j = 2; j <= keys[i].length; j++)
            set[keys[i].slice(0, j)] = true;
    }
    return set;
}

function _hasObject(tags) {
    return tags.indexOf("glass") >= 0 || tags.indexOf("site") >= 0 || tags.indexOf("sites") >= 0 || tags.indexOf("clip") >= 0 || tags.indexOf("here") >= 0;
}

// True when `tags` (null for an unknown word) has one of `some`
function _hasAny(tags, some) {
    if (tags === null)
        return false;
    for (var i = 0; i < some.length; i++) {
        if (tags.indexOf(some[i]) >= 0)
            return true;
    }
    return false;
}

function _isStop(tags) {
    return tags !== null && tags[0] === "stop";
}

// The index of the word after (step 1) or before (step -1) word i that is
// not a stop word, or -1
function _near(hits, i, step) {
    for (var j = i + step; j >= 0 && j < hits.length; j += step) {
        if (!_isStop(hits[j]))
            return j;
    }
    return -1;
}

// Lowercase, without accents
function _fold(text) {
    return String(text === undefined || text === null ? "" : text).toLowerCase().normalize("NFD").replace(MARKS_RX, "");
}

// The tags of a word, or of its head before a hyphen ("désactive-le");
// null for an unknown word
function _exact(w) {
    var t = LEX[w];
    if (t !== undefined)
        return t;
    var cut = w.indexOf("-");
    return cut > 0 && LEX[w.slice(0, cut)] !== undefined ? LEX[w.slice(0, cut)] : null;
}

// True when a from i and b from j are the same letters
function _sameFrom(a, i, b, j) {
    if (a.length - i !== b.length - j)
        return false;
    while (i < a.length) {
        if (a.charCodeAt(i++) !== b.charCodeAt(j++))
            return false;
    }
    return true;
}

// True when a and b differ by at most one letter added, removed or
// changed, or by two neighbour letters swapped ("exculre")
function _within1(a, b) {
    var la = a.length;
    var lb = b.length;
    if (la - lb > 1 || lb - la > 1)
        return false;
    var i = 0;
    while (i < la && i < lb && a.charCodeAt(i) === b.charCodeAt(i))
        i++;
    if (la > lb)
        return _sameFrom(a, i + 1, b, i);
    if (lb > la)
        return _sameFrom(a, i, b, i + 1);
    if (i === la)
        return true;
    return _sameFrom(a, i + 1, b, i + 1) || (a.charCodeAt(i) === b.charCodeAt(i + 1) && a.charCodeAt(i + 1) === b.charCodeAt(i) && _sameFrom(a, i + 2, b, i + 2));
}

// The tags of every word that starts with `w` (a last word cut short),
// without "not", "plus", "why" or "stop": a negation or a question counts
// only typed in full.
// keep: the only tags kept (null: all); drop: tags left out (null: none)
function _prefixTags(w, keep, drop) {
    var out = null;
    for (var i = 0; i < LEX_KEYS.length; i++) {
        if (LEX_KEYS[i].lastIndexOf(w, 0) !== 0)
            continue;
        var tags = LEX[LEX_KEYS[i]];
        for (var j = 0; j < tags.length; j++) {
            var tag = tags[j];
            if (tag === "not" || tag === "plus" || tag === "why" || tag === "stop" || tag === "pct" || (keep !== null && keep.indexOf(tag) < 0) || (drop !== null && drop.indexOf(tag) >= 0))
                continue;
            out = out || [];
            if (out.indexOf(tag) < 0)
                out.push(tag);
        }
    }
    return out;
}

// The tags of the first word `w` is one typo away from, or null. The
// plural of one of ours is another word, no typo ("verres", "onglets")
function _typoTags(w, keys) {
    if (w.length < 5 || NEVER_FUZZ[w] === true)
        return null;
    for (var i = 0; i < keys.length; i++) {
        if (_within1(w, keys[i]) && w !== keys[i] + "s")
            return LEX[keys[i]];
    }
    return null;
}

function _add(cmds, cmd, value, delta) {
    for (var i = 0; i < cmds.length; i++) {
        if (cmds[i].cmd === cmd)
            return;
    }
    cmds.push({"cmd": cmd, "value": value === undefined ? null : value, "delta": delta === undefined ? null : delta});
}

// True when word k is unknown: not one of ours, nor the start of one while
// it is typed (the last word, open)
function _unknown(words, hits, k, open) {
    return k >= 0 && hits[k] === null && !(open && k === words.length - 1 && LEX_PREFIX[words[k]] === true);
}

// The excluded sites a phrase asks for ({cmds: [], list: true, filter}), or
// null. anchor is its last list word, or the site word right after it
// ("excluded sites git"): the words after it filter the list. A list word
// lists the sites when nothing before it asks to act ("liste des
// exclusions", "excluded site", "verre liste"); a word that is both exclude
// and list ("exclus", "blocked") only after a plural sites word ("sites
// exclus", "blocked sites"), not after the site ("exclus ce site").
function _listQuery(words, hits, anchor, open, object) {
    var n = words.length;
    var pure = false;
    var both = false;
    var plural = false;
    var single = false;
    var acts = false;
    for (var i = 0; i <= anchor; i++) {
        var h = hits[i];
        if (h === null)
            continue;
        var listWord = h.indexOf("list") >= 0;
        if (listWord && h.indexOf("exclude") >= 0)
            both = true;
        else if (listWord)
            pure = true;
        else if (_hasAny(h, ACTS))
            acts = true;
        // a last word cut short is not yet "sites" ("transparence ex")
        plural = plural || (h.indexOf("sites") >= 0 && !(open && i === n - 1));
        single = single || h.indexOf("site") >= 0;
    }
    if (acts || !((pure && object) || (both && plural && !single)))
        return null;
    var filter = [];
    for (i = anchor + 1; i < n; i++) {
        if (!_isStop(hits[i]) && !_hasAny(hits[i], ["glass"]))
            filter.push(words[i]);
    }
    return {"cmds": [], "list": true, "filter": filter.join(" ")};
}

// The query of a phrase ({cmds, list, filter}, see queryFor()), or null when
// it does not name both an object and an intent. A query without any object
// word leaves after the lookup of its words, one lookup of its last word
// and a typo check of its long unknown words against the object words.
function interpret(text) {
    var raw = String(text === undefined || text === null ? "" : text);
    var folded = _fold(raw).replace(NT_RX, " not");
    var parts = folded.split(SEPARATORS_RX);
    var words = [];
    var exact = [];
    var object = false;
    for (var i = 0; i < parts.length; i++) {
        var w = parts[i].replace(EDGES_RX, "");
        if (!w)
            continue;
        var t = _exact(w);
        words.push(w);
        exact.push(t);
        object = object || (t !== null && _hasObject(t));
    }
    var n = words.length;
    if (n < 2)
        return null;
    // The last word, cut short while it is typed (a stop word too: "de" may
    // be the start of "désactive")
    var open = !TRAIL_SPACE_RX.test(raw) && words[n - 1].length >= 2 && (exact[n - 1] === null || exact[n - 1][0] === "stop");
    if (!object) {
        // A whole stop word is not an object typed ("default browser" is
        // not "browserglass", "disable web" not "website")
        var fuzzy = open && exact[n - 1] === null && OBJECT_PREFIX[words[n - 1]] === true;
        for (i = 0; i < n && !fuzzy; i++)
            fuzzy = exact[i] === null && _typoTags(words[i], OBJECT_TYPO_KEYS) !== null;
        if (!fuzzy)
            return null;
    }

    // The tags of each word: its own, those of a number, of the word it is
    // one typo away from, or for the last word cut short those of the words
    // it starts (after a list word only a site word: the rest filters the
    // list; after an intent no other intent: "ne mets pas de verre su")
    var hits = [];
    var listBefore = false;
    var intentBefore = false;
    var anchor = -1;
    for (i = 0; i < n; i++) {
        var hit = exact[i];
        if (VALUE_RX.test(words[i]))
            hit = NUMBER_TAGS;
        else if (i === n - 1 && open)
            hit = _prefixTags(words[i], listBefore ? SITE_TAGS : null, !listBefore && intentBefore ? INTENTS : null);
        if (hit === null && exact[i] === null)
            hit = _typoTags(words[i], TYPO_KEYS);
        hits.push(hit);
        if (hit !== null && hit.indexOf("list") >= 0)
            anchor = i;
        listBefore = listBefore || anchor >= 0;
        intentBefore = intentBefore || _hasAny(hit, INTENTS);
    }

    var tags = {};
    var meaningful = 0;
    var glass = 0;
    var quality = 0;
    var numberAt = -1;
    for (i = 0; i < n; i++) {
        var h = hits[i];
        if (h === null || _isStop(h))
            continue;
        meaningful++;
        if (h === NUMBER_TAGS) {
            if (numberAt < 0)
                numberAt = i;
            continue;
        }
        for (var j = 0; j < h.length; j++)
            tags[h[j]] = true;
        if (h.indexOf("glass") >= 0)
            glass++;
        if (quality === 0 && h.indexOf("transp") >= 0)
            quality = -1;
        else if (quality === 0 && h.indexOf("opaque") >= 0)
            quality = 1;
    }
    // One word is never both the object and the intent
    if (meaningful < 2)
        return null;

    if (anchor >= 0) {
        var next = _near(hits, anchor, 1);
        var siteBefore = false;
        for (i = 0; i < anchor; i++)
            siteBefore = siteBefore || _hasAny(hits[i], SITE_TAGS);
        if (!siteBefore && next >= 0 && _hasAny(hits[next], SITE_TAGS))
            anchor = next;
        var listed = _listQuery(words, hits, anchor, open, glass > 0 || tags.site === true || tags.sites === true);
        if (listed !== null)
            return listed;
    }

    // An intent or an object aimed at something unknown is not ours: a word
    // of 3 letters or more right after an on, off, exclude or include word
    // ("disable javascript on this site", "glass off for youtube"), or
    // after a glass or site word ("désactive le verre sur github", "remove
    // page numbers"), unless that glass word comes first, as in a shortcut
    // ("glass switch off", the plugin view's "make it 70")
    for (i = 0; i < n; i++) {
        var aimed = (_hasAny(hits[i], ACTS) && hits[i].indexOf("list") < 0) || _hasAny(hits[i], i > 0 ? OBJECT_TAGS : SITE_TAGS);
        if (!aimed)
            continue;
        var after = _near(hits, i, 1);
        if (_unknown(words, hits, after, open) && words[after].length >= 3)
            return null;
    }

    // A question asks the status, whatever it names ("pourquoi pas de verre
    // ici", "why is the glass off")
    if (tags.why === true)
        return glass > 0 ? {"cmds": [{"cmd": "status", "value": null, "delta": null}], "list": false, "filter": ""} : null;

    var on = tags.on === true || (tags.put === true && (glass > 0 || tags.list === true));
    var off = tags.off === true;
    var exclude = tags.exclude === true;
    var include = tags.include === true;
    var acting = on || off || exclude || include;

    // A number is the opacity with a glass word. Next to another intent
    // only with "%" or next to the glass word ("glass off for 5 minutes" is
    // off); never before an unknown word ("10 min"). A sign, or more or
    // less, makes it a change ("glass +10", "increase opacity by 20")
    var number = null;
    var sign = 0;
    if (numberAt >= 0 && glass > 0) {
        var unit = _near(hits, numberAt, 1);
        var keep = !_unknown(words, hits, unit, open) && !(open && unit === n - 1 && PCT_PREFIX[words[unit]] !== true);
        if (keep && (acting || tags.status || tags.sync || tags.settings || tags.clip)) {
            var before = _near(hits, numberAt, -1);
            keep = words[numberAt].slice(-1) === "%" || _hasAny(exact[numberAt + 1] || null, ["pct"]) || _hasAny(before >= 0 ? hits[before] : null, ["glass"]) || _hasAny(unit >= 0 ? hits[unit] : null, ["glass"]);
        }
        if (keep) {
            number = parseInt(words[numberAt], 10);
            var m = SIGN_RX.exec(folded);
            sign = m ? (m[2] === "-" ? -1 : 1) : 0;
        }
    }
    // "plus" with no quality word, number nor other intent is "no more"
    // ("plus de verre sur ce site")
    var not = tags.not === true || (tags.plus === true && quality === 0 && number === null && !acting);
    if (not) {
        if (!acting) {
            // Alone it takes an object ("pas de verre", "no glass", "no more
            // glass"), never a verb ("le verre ne marche pas", "glass not
            // working")
            var negated = false;
            for (i = 0; i < n && !negated; i++) {
                var k = _hasAny(hits[i], NOT_TAGS) ? _near(hits, i, 1) : -1;
                negated = k >= 0 && hits[k] !== null && (_hasObject(hits[k]) || _hasAny(hits[k], NOT_TAGS));
            }
            if (!negated)
                return null;
            off = glass > 0;
        } else {
            var was = on;
            on = off;
            off = was;
            was = exclude;
            exclude = include;
            include = was;
        }
    }
    var site = tags.site === true || (tags.here === true && (glass > 0 || exclude || include));
    if (!(glass > 0 || site || tags.sites || tags.clip))
        return null;

    var cmds = [];
    var relative = sign !== 0 || (!not && (tags.more === true || tags.less === true));
    if (number !== null && relative)
        _add(cmds, "opacity", null, number * (sign !== 0 ? sign : (tags.more ? 1 : -1)) * (quality || 1));
    else if (number !== null)
        _add(cmds, "opacity", clampOpacity(quality < 0 ? 100 - number : number));
    else if (relative && quality !== 0)
        _add(cmds, "opacity", null, OPACITY_STEP * (tags.more ? 1 : -1) * quality);
    else if (tags.default === true && glass > 0)
        _add(cmds, "opacity", "default");
    if (tags.clip && (exclude || (off && glass > 0)))
        _add(cmds, "clipboard");
    // A plural acts on the current site only with a list word ("retire des
    // exclusions"): "supprimer des pages", "remove pages from pdf" are not
    // ours
    if (site || (tags.sites && tags.list)) {
        // Putting the site in the list excludes it, taking it out includes it
        if (tags.list && (on || off)) {
            _add(cmds, on ? "exclude" : "include");
        } else {
            if (off || exclude)
                _add(cmds, "exclude");
            if (on || include)
                _add(cmds, "include");
        }
    }
    if (glass > 0) {
        if (on)
            _add(cmds, "on");
        if (off)
            _add(cmds, "off");
        if (exclude)
            _add(cmds, "exclude");
        if (include)
            _add(cmds, "include");
        if (tags.status)
            _add(cmds, "status");
        if (tags.sync)
            _add(cmds, "sync");
        if (tags.settings)
            _add(cmds, "settings");
        if (tags.opacity && glass > 1)
            _add(cmds, "opacity");
    }
    if (tags.list && cmds.length > 0)
        _add(cmds, "list");
    return cmds.length > 0 ? {"cmds": cmds, "list": false, "filter": ""} : null;
}

// True when the items of `q` show the current site (exclude or include)
function needsSite(q) {
    if (!q || q.list || !Array.isArray(q.cmds))
        return false;
    return q.cmds.some(function (c) {
        return c.cmd === "exclude" || c.cmd === "include";
    });
}

// ---------------------------------------------------------------------------
// Excluded sites
// ---------------------------------------------------------------------------

// The domain of one excludedSites entry ({domain} or a bare string), "" when
// it has none
function entryDomain(entry) {
    var text = Logic._isObject(entry) ? entry.domain : entry;
    return typeof text === "string" ? Logic.normDomain(text) : "";
}

// The excluded domains, normalised, each once, in order
function excludedDomains(excludedSites) {
    var list = Array.isArray(excludedSites) ? excludedSites : [];
    var out = [];
    for (var i = 0; i < list.length; i++) {
        var d = entryDomain(list[i]);
        if (d && out.indexOf(d) < 0)
            out.push(d);
    }
    return out;
}

// An exclusion covers its domain and every subdomain
function covers(entry, host) {
    var e = Logic.normDomain(entry);
    var h = Logic.normDomain(host);
    return e !== "" && h !== "" && (h === e || h.slice(-(e.length + 1)) === "." + e);
}

function _covered(domains, host) {
    return domains.some(function (d) {
        return covers(d, host);
    });
}

// The excluded domains that cover `host`, in list order
function _covering(domains, host) {
    return domains.filter(function (d) {
        return covers(d, host);
    });
}

// ---------------------------------------------------------------------------
// Items
// ---------------------------------------------------------------------------

function _item(id, cmd, name, comment, icon, rank) {
    return {
        "id": "browserGlass:" + id,
        "name": name,
        "comment": comment,
        "icon": icon,
        "keywords": [],
        "_preScored": 1000 - rank,
        "nameTr": true,
        "nameArg": "",
        "commentArg": "",
        "commentMore": [],
        "bgCmd": cmd,
        "bgValue": null,
        "bgSite": null
    };
}

function _siteOk(site) {
    return Logic._isObject(site) && typeof site.error !== "string" && typeof site.domain === "string" && site.domain !== "";
}

function _command(cmd) {
    for (var i = 0; i < COMMANDS.length; i++) {
        if (COMMANDS[i].cmd === cmd)
            return COMMANDS[i];
    }
    return null;
}

// The opacity the browsers get now, in percent: the override when it is on,
// else what the last status or sync read from DMS
function currentOpacity(state) {
    var s = state || {};
    if (s.opacityOverride === true)
        return Math.round(Logic.opacityFraction(s.opacity) * 100);
    var glass = Logic._isObject(s.status) && Logic._isObject(s.status.glass) ? s.status.glass : null;
    if (glass && typeof glass.opacity === "number")
        return Math.round(glass.opacity * 100);
    if (Logic._isObject(s.lastSync) && typeof s.lastSync.opacity === "number" && s.lastSync.opacity > 0)
        return Math.round(s.lastSync.opacity * 100);
    return Logic.DEFAULTS.opacity;
}

// The opacity DMS gives (its window rules), in percent, as the last status
// read it; null when unknown
function dmsOpacity(state) {
    var s = state || {};
    var glass = Logic._isObject(s.status) && Logic._isObject(s.status.glass) ? s.status.glass : null;
    if (glass && typeof glass.dms_opacity === "number")
        return Math.round(glass.dms_opacity * 100);
    if (glass && glass.opacity_source === "dms" && typeof glass.opacity === "number")
        return Math.round(glass.opacity * 100);
    return null;
}

// The status item's comment, as [text, arg] parts: what the bar widget's
// status says first (components/StatusBlock.qml headline, opacity line) and
// the browsers to restart
function statusParts(state) {
    var s = state || {};
    var status = Logic._isObject(s.status) ? s.status : null;
    var glass = status && Logic._isObject(status.glass) ? status.glass : null;
    var sync = Logic._isObject(s.lastSync) ? s.lastSync : null;
    if (!status && !sync)
        return [[launcherText("noStatus"), ""]];
    var reason = glass ? String(glass.reason || "") : String(sync.reason || "");
    var parts = [[s.glassActive === true ? launcherText("isOn") : Logic.reasonText(reason), ""]];
    if (glass && typeof glass.opacity === "number") {
        var sources = {
            "override": "opacityOverride",
            "forced": "opacityForced",
            "default": "opacityOwn"
        };
        var source = sources[glass.opacity_source] || "opacityDms";
        parts.push([launcherText(source), String(Math.round(glass.opacity * 100))]);
    }
    var restart = (status && Array.isArray(status.browsers) ? status.browsers : []).filter(function (b) {
        return Logic._isObject(b) && b.restart_needed === true;
    });
    if (restart.length > 0)
        parts.push([launcherText("restart"), Logic.familyNames(restart).join(", ")]);
    return parts;
}

// The command items for `cmds` (COMMANDS entries from matchCommands(), or
// interpret()'s {cmd, value, delta}), in order. state:
//   site            the current site (null: not known yet)
//   excludedSites   the pluginData list
//   glassEnabled    the glassEnabled setting
//   opacityOverride, opacity   the pluginData settings
//   status, lastSync, glassActive   the daemon's shared variables
function commandItems(cmds, state) {
    var s = state || {};
    var domains = excludedDomains(s.excludedSites);
    var site = s.site === undefined ? null : s.site;
    var list = Array.isArray(cmds) ? cmds : [];
    var out = [];
    for (var i = 0; i < list.length; i++) {
        var c = _command(list[i].cmd);
        if (c === null)
            continue;
        // on and off are named as actions; their toasts say the state
        var item = _item(c.cmd, c.cmd, launcherText(c.cmd === "on" || c.cmd === "off" ? c.cmd + "Item" : c.cmd), "", c.icon, out.length);
        item.keywords = [c.cmd].concat(c.alias);
        if (c.cmd === "on" || c.cmd === "off") {
            item.comment = launcherText(s.glassEnabled === false ? "isOff" : "isOn");
        } else if (c.cmd === "list") {
            item.comment = launcherText(domains.length === 0 ? "count0" : (domains.length === 1 ? "count1" : "countN"));
            item.commentArg = domains.length > 1 ? String(domains.length) : "";
        } else if (c.cmd === "opacity") {
            var now = currentOpacity(s);
            var value = typeof list[i].value === "number" ? list[i].value : (typeof list[i].delta === "number" ? now + list[i].delta : null);
            item.commentArg = String(now);
            if (list[i].value === "default") {
                item.id += ":default";
                item.name = launcherText("opacityDefault");
                item.bgValue = "default";
                // What it gives, when the status knows DMS's opacity: at
                // 100% (opaque DMS windows) the plugin's own opacity
                var dms = dmsOpacity(s);
                item.comment = launcherText(dms === null ? "opacityNow" : (dms >= 100 ? "opacityOwn" : "opacityDms"));
                if (dms !== null)
                    item.commentArg = String(dms >= 100 ? Math.round(Logic.opacityFraction(s.opacity) * 100) : dms);
            } else if (value === null) {
                item.comment = launcherText("opacityHint");
            } else {
                value = clampOpacity(value);
                item.id += ":" + value;
                item.name = launcherText("opacitySet");
                item.nameArg = String(value);
                item.comment = launcherText("opacityNow");
                item.bgValue = value;
                if (value >= OPACITY_MAX)
                    item.commentMore = [[launcherText("noGlass"), ""]];
            }
        } else if (c.cmd === "status") {
            var parts = statusParts(s);
            item.comment = parts[0][0];
            item.commentArg = parts[0][1];
            item.commentMore = parts.slice(1);
        } else if (c.cmd === "clipboard" || c.cmd === "sync" || c.cmd === "settings") {
            item.comment = launcherText(c.cmd + "Hint");
        } else if (site === null) {
            item.comment = launcherText("finding");
        } else if (!_siteOk(site)) {
            item.comment = launcherText(Logic._isObject(site) ? site.error : "failed");
        } else {
            // include names the exclusions it removes, as its toast does (a
            // host-only entry is not the registrable domain)
            var listed = _covering(domains, site.host || site.domain);
            item.commentArg = site.domain;
            if (c.cmd === "exclude") {
                item.comment = launcherText(_covered(domains, site.domain) ? "alreadyExcluded" : "withSubdomains");
            } else {
                item.comment = launcherText(listed.length > 0 ? "isExcluded" : "notExcluded");
                if (listed.length > 0)
                    item.commentArg = listed.join(", ");
            }
            if (site.provisional !== true)
                item.bgSite = {"host": site.host || site.domain, "domain": site.domain, "source": site.source || "", "age": typeof site.age === "number" ? site.age : null};
        }
        out.push(item);
    }
    return out;
}

// The items of the excluded sites ("sites exclus [filter]", "gs list
// [filter]"): one per excluded site whose domain holds the filter (Enter
// removes it), or one item that does nothing when the list is empty. Past
// LIST_MAX, the first LIST_MAX - 1 and an item that does nothing: "N more:
// type excluded sites <filter>" (DMS shows at most LIST_MAX items of a
// plugin in its global search). `all`: every site, for DMS's plugin view,
// which shows them all.
function listItems(filter, excludedSites, all) {
    var domains = excludedDomains(excludedSites);
    if (domains.length === 0) {
        var empty = _item("list-empty", "none", launcherText("count0"), "", "material:info", 0);
        return [empty];
    }
    var f = String(filter || "").trim().toLowerCase();
    var shown = domains.filter(function (d) {
        return !f || d.indexOf(f) >= 0;
    });
    var count = shown.length > LIST_MAX && all !== true ? LIST_MAX - 1 : shown.length;
    var out = [];
    for (var i = 0; i < count; i++) {
        var item = _item("list:" + shown[i], "list-remove", shown[i], launcherText("removeHint"), "material:undo", i);
        item.nameTr = false;
        item.keywords = [shown[i]];
        item.bgSite = {"host": shown[i], "domain": shown[i], "source": "list", "age": null};
        out.push(item);
    }
    if (count < shown.length) {
        var more = _item("list-more", "none", launcherText("listMore"), "", "material:more_horiz", count);
        more.nameArg = String(shown.length - count);
        out.push(more);
    }
    return out;
}

// True when DMS's launcher asks from its plugin view: the Browse entry of
// Browser Glass (the view filtered to it) or the Plugins tab, where a query
// is typed for the plugins only. `stack` is the call stack text (new
// Error().stack) of getItems(): a call of the launcher's performSearch(),
// not of its plugin phase (the global search and the home page, which also
// asks with "") nor of its refresh of plugin results. DMS gives getItems()
// nothing else that tells them apart. An unknown stack is no plugin view.
function fromPluginView(stack) {
    var s = typeof stack === "string" ? stack : "";
    if (!STACK_SEARCH_RX.test(s))
        return false;
    return !STACK_PHASE_RX.test(s);
}

// The query of a raw launcher text, or null when it is not ours:
//   {cmds: [{cmd, value, delta}...] best first, list: false, filter: ""}
//   {cmds: [], list: true, filter}   the excluded sites
// A shortcut ("glass ...", parseQuery()) answers a command name, else the
// text is a phrase (interpret()). In the plugin view (fromPluginView()) the
// bare words work too ("" lists the commands, "on", "list x").
function queryFor(text, pluginView) {
    var t = String(text === undefined || text === null ? "" : text);
    var p = parseQuery(t);
    if (p === null && pluginView === true) {
        t = "glass " + t.replace(LEAD_SPACE_RX, "");
        p = parseQuery(t);
    }
    if (p === null)
        return interpret(t);
    if (p.word === "list")
        return {"cmds": [], "list": true, "filter": p.rest};
    if (p.rest === "") {
        var cmds = matchCommands(p.word);
        if (cmds.length > 0)
            return {"cmds": cmds, "list": false, "filter": ""};
    }
    return interpret(t);
}

// The items of a query (queryFor()); `all`: the plugin view's full list
function queryItems(q, state, all) {
    if (!q)
        return [];
    var s = state || {};
    if (q.list)
        return listItems(q.filter, s.excludedSites, all === true);
    return commandItems(q.cmds, s);
}

// Every item for a raw launcher query ([] when it is not ours)
function itemsFor(text, state, pluginView) {
    return queryItems(queryFor(text, pluginView), state, pluginView === true);
}

// ---------------------------------------------------------------------------
// Actions and toasts
// ---------------------------------------------------------------------------
// A toast is {level, text, textArg, details, detailsTr, detailsArg}: text
// (and details when detailsTr) are source strings; the args fill "%1".

function _toast(level, key, arg) {
    var text = launcherText(key);
    return {"level": level, "text": text, "textArg": arg === undefined ? "" : String(arg), "details": "", "detailsTr": false, "detailsArg": ""};
}

// The warning for a site that could not be told (an active-site error)
function refusalToast(error) {
    var code = SITE_ERRORS.indexOf(error) >= 0 ? error : "failed";
    var t = _toast("warning", code);
    if (code === "failed") {
        var hint = launcherText("retry");
        t.details = hint;
        t.detailsTr = true;
    }
    return t;
}

// What an action does, from the current excludedSites:
//   {save: null | {key, value}, toasts: [now], pending: null | {kind,
//    domain, source, age, on}, reopen}
// save is written to the plugin data (then a sync runs at once); pending is
// the toast to resolve once that sync is done (toastFor()); reopen asks to
// show "glass list" again.
function planAction(a, excludedSites) {
    var plan = {"save": null, "toasts": [], "pending": null, "reopen": false};
    var act = Logic._isObject(a) ? a : {};
    var list = Array.isArray(excludedSites) ? excludedSites.slice() : [];
    var domains = excludedDomains(list);
    var kind = act.kind;
    if (kind === "on" || kind === "off") {
        plan.save = {"key": "glassEnabled", "value": kind === "on"};
        plan.pending = {"kind": "glass", "on": kind === "on", "domain": "", "source": "", "age": null};
        return plan;
    }
    if (kind !== "exclude" && kind !== "include" && kind !== "list-remove") {
        plan.toasts.push(refusalToast("failed"));
        return plan;
    }
    if (typeof act.error === "string" && act.error) {
        plan.toasts.push(refusalToast(act.error));
        return plan;
    }
    var domain = Logic.normDomain(act.domain);
    if (!domain) {
        plan.toasts.push(refusalToast("failed"));
        return plan;
    }
    var source = typeof act.source === "string" ? act.source : "";
    var age = typeof act.age === "number" ? act.age : null;
    if (kind === "exclude") {
        if (_covered(domains, domain)) {
            plan.toasts.push(_toast("info", "alreadyExcluded", domain));
            return plan;
        }
        plan.save = {"key": "excludedSites", "value": list.concat([{"domain": domain}])};
        plan.pending = {"kind": "exclude", "domain": domain, "source": source, "age": age};
        return plan;
    }
    var host = kind === "include" ? Logic.normDomain(act.host || domain) : domain;
    var kept = list.filter(function (e) {
        var d = entryDomain(e);
        return kind === "include" ? !covers(d, host) : d !== domain;
    });
    plan.reopen = kind === "list-remove";
    if (kept.length === list.length) {
        plan.toasts.push(_toast("info", "notExcluded", domain));
        return plan;
    }
    // The toast names the exclusions removed, not the registrable domain
    var removed = kind === "include" ? _covering(domains, host).join(", ") : domain;
    plan.save = {"key": "excludedSites", "value": kept};
    plan.pending = {"kind": "include", "domain": removed, "source": source, "age": age};
    return plan;
}

// The toast for a pending action once its sync is done (parseSync()'s
// outcome), or null (a failed sync shows its own error toast). It applied
// live when the add-on of a browser acknowledged the new list, the site came
// from the add-on (or the list) and live control is on. "glass on" while the
// sync says glass is still off (DMS blur off, opacity 100%...) warns why.
// The daemon's own pending kinds: {kind: "opacity", value} (value
// "default": DMS's, which the sync gives) and {kind: "sync"}.
function toastFor(pending, outcome, liveControl) {
    if (!Logic._isObject(pending) || !outcome || !outcome.ok)
        return null;
    if (pending.kind === "glass") {
        var r = Logic._isObject(outcome.result) ? outcome.result : {};
        if (pending.on && r.glass === false) {
            var w = _toast("warning", "onNotShown");
            w.details = Logic.reasonText(r.reason);
            w.detailsTr = true;
            return w;
        }
        return _toast("info", pending.on ? "on" : "off");
    }
    if (pending.kind === "opacity" && pending.value === "default") {
        var d = _toast("info", "opacityDefault");
        var synced = Logic._isObject(outcome.result) ? outcome.result.opacity : 0;
        if (typeof synced === "number" && synced > 0) {
            d.details = launcherText("opacityNow");
            d.detailsTr = true;
            d.detailsArg = String(Math.round(synced * 100));
        }
        return d;
    }
    if (pending.kind === "opacity") {
        var o = _toast("info", "opacitySet", pending.value);
        if (pending.value >= OPACITY_MAX) {
            o.details = launcherText("noGlass");
            o.detailsTr = true;
        }
        return o;
    }
    if (pending.kind === "sync")
        return _toast("info", "synced");
    var live = outcome.result && Logic._isObject(outcome.result.live) ? outcome.result.live : {};
    var applied = liveControl !== false && (live.acked || 0) > 0 && (pending.source === "companion" || pending.source === "list");
    var key = pending.kind === "exclude" ? (applied ? "excluded" : "excludedRestart") : (applied ? "included" : "includedRestart");
    var t = _toast("info", key, pending.domain);
    if (pending.source === "session" && typeof pending.age === "number" && pending.age > SESSION_AGE_NOTE_S) {
        var note = launcherText("sessionAge");
        t.details = note;
        t.detailsTr = true;
        t.detailsArg = Math.round(pending.age) + " s";
    }
    return t;
}

// True for a resolved site action toast (of toastFor()) that says itself a
// restart is needed: the sync's generic restart toast is left out then. A
// live one keeps it, as another change may still need the restart.
function replacesRestartToast(toast) {
    return Logic._isObject(toast) && (toast.text === launcherText("excludedRestart") || toast.text === launcherText("includedRestart"));
}
