// Save/load round trip the way the game does it (InkMaster.Save / Memory.Save / Memory.PreLoad):
// state.ToJson -> JSONObject string -> Print -> file -> JSONObject.Create -> state.LoadJson.
// usage: savetest <story.json> <knot> <stepsBeforeSave> <stepsAfter> <seed>
using Ink.Runtime;
using Defective.JSON;

string json = File.ReadAllText(args[0]).TrimStart('﻿');
string knot = args[1];
int before = int.Parse(args[2]), after = int.Parse(args[3]), seed = int.Parse(args[4]);

Story NewStory() {
    var s = new Story(json) { allowExternalFunctionFallbacks = true };
    s.variablesState["SHOW_NARRATIVE_CONTENT"] = true;
    return s;
}
List<string> Play(Story s, int steps, Random rng) {
    var log = new List<string>();
    for (int i = 0; i < steps; i++) {
        if (s.canContinue) { var l = s.Continue().TrimEnd('\n'); if (l.Trim().Length > 0) log.Add(l); }
        else if (s.currentChoices.Count > 0) { int p = rng.Next(s.currentChoices.Count); log.Add($">> {s.currentChoices[p].text}"); s.ChooseChoiceIndex(p); }
        else break;
    }
    return log;
}

var a = NewStory(); a.ChoosePathString(knot);
var rngA = new Random(seed);
var pre = Play(a, before, rngA);
string lastLine = pre.LastOrDefault(l => !l.StartsWith(">>")) ?? "";

// --- save exactly like the game
var save = JSONObject.emptyObject;
var inner = JSONObject.emptyObject;
inner["Story"] = (JSONObject)a.state.ToJson();
save["INK"] = inner;
save["PrimaryText0"] = (JSONObject)lastLine;
save["SpeakerName0"] = (JSONObject)"Хант";
save["Quotes"] = (JSONObject)"«кавычки» \"двойные\" — тире, ё, \\ обратный слэш";
string text = save.Print();
string path = System.IO.Path.Combine(System.IO.Path.GetTempPath(), "pb_savetest.txt");
File.WriteAllText(path, text);

// --- load exactly like the game
var loaded = JSONObject.Create(File.ReadAllText(path));
var b = NewStory();
b.state.LoadJson(loaded["INK"]["Story"].stringValue);

// continue both with identical choice sequences
var rngB = new Random(seed * 7919); var rngA2 = new Random(seed * 7919);
var contA = Play(a, after, rngA2);
var contB = Play(b, after, rngB);

bool same = contA.SequenceEqual(contB);
Console.WriteLine($"file has raw Cyrillic: {text.Contains("Хант")}, \\u escapes: {text.Contains("\\u04")}");
Console.WriteLine($"PrimaryText round trip: {loaded["PrimaryText0"].stringValue == lastLine}  [{lastLine}]");
Console.WriteLine($"SpeakerName round trip: {loaded["SpeakerName0"].stringValue == "Хант"}");
Console.WriteLine($"Quotes round trip:      {loaded["Quotes"].stringValue == "«кавычки» \"двойные\" — тире, ё, \\ обратный слэш"}  [{loaded["Quotes"].stringValue}]");
Console.WriteLine($"story continues identically after load: {same} ({contA.Count} vs {contB.Count} lines)");
if (!same) { for (int i = 0; i < Math.Min(contA.Count, contB.Count); i++) if (contA[i] != contB[i]) { Console.WriteLine($"first diff #{i}:\n A: {contA[i]}\n B: {contB[i]}"); break; } }
Console.WriteLine("sample after load: " + string.Join(" | ", contB.Take(4)));
