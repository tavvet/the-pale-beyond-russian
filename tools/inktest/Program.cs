// Plays an Ink knot with the game's own Ink runtime and prints lines/choices.
// usage: inktest <story.json> <knot> [maxSteps] [choiceSeed] [forcedChoices e.g. 0,2,1]
using Ink.Runtime;

var json = File.ReadAllText(args[0]).TrimStart('﻿');
var story = new Story(json) { allowExternalFunctionFallbacks = true };
story.onError += (msg, type) => Console.WriteLine($"[{type}] {msg}");
story.variablesState["SHOW_NARRATIVE_CONTENT"] = true;
story.ChoosePathString(args[1]);
int max = args.Length > 2 ? int.Parse(args[2]) : 200;
var rng = new Random(args.Length > 3 ? int.Parse(args[3]) : 1);
var forced = new Queue<int>(args.Length > 4 ? args[4].Split(",").Select(int.Parse) : Array.Empty<int>());
for (int step = 0; step < max; step++)
{
    if (story.canContinue)
    {
        var line = story.Continue().TrimEnd('\n');
        if (line.Trim().Length > 0) Console.WriteLine(line);
    }
    else if (story.currentChoices.Count > 0)
    {
        foreach (var c in story.currentChoices) Console.WriteLine($"   > [{c.index}] {c.text}");
        var pick = forced.Count > 0 ? forced.Dequeue() : rng.Next(story.currentChoices.Count);
        Console.WriteLine($"   >> {pick}");
        story.ChooseChoiceIndex(pick);
    }
    else break;
}
