// List or replace string literals (ldstr) in a .NET assembly, e.g. the game's Assembly-CSharp.dll.
//
//   csstrings list  <in.dll> <out.json>
//       every ldstr as {"method": "Ns.Type::Method", "index": n, "text": "..."}; index = n-th ldstr in that method
//   csstrings patch <in.dll> <map.json> <out.dll> [Managed dir for references]
//       map.json: [{"method": "Ns.Type::Method", "text": "English", "ru": "Русский"}, ...]
//       replaces every ldstr with exactly that text inside that method; fails if an entry matches nothing
using System.Text.Json;
using Mono.Cecil;
using Mono.Cecil.Cil;

static string MethodKey(MethodDefinition m) => $"{m.DeclaringType.FullName}::{m.Name}";

static IEnumerable<MethodDefinition> AllMethods(ModuleDefinition mod)
{
    foreach (var t in mod.GetTypes())
        foreach (var m in t.Methods)
            if (m.HasBody) yield return m;
}

if (args.Length < 3) { Console.Error.WriteLine("usage: csstrings list <in.dll> <out.json> | patch <in.dll> <map.json> <out.dll> [managed dir]"); return 2; }

var resolver = new DefaultAssemblyResolver();
resolver.AddSearchDirectory(Path.GetDirectoryName(Path.GetFullPath(args[1])));
if (args.Length > 4) resolver.AddSearchDirectory(args[4]);

if (args[0] == "list")
{
    using var mod = ModuleDefinition.ReadModule(args[1], new ReaderParameters { AssemblyResolver = resolver });
    var rows = new List<Dictionary<string, object>>();
    foreach (var m in AllMethods(mod))
    {
        int i = 0;
        foreach (var ins in m.Body.Instructions)
            if (ins.OpCode == OpCodes.Ldstr)
                rows.Add(new() { ["method"] = MethodKey(m), ["index"] = i++, ["text"] = (string)ins.Operand });
    }
    File.WriteAllText(args[2], JsonSerializer.Serialize(rows, new JsonSerializerOptions { WriteIndented = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping }));
    Console.WriteLine($"{rows.Count} ldstr in {rows.Select(r => r["method"]).Distinct().Count()} methods -> {args[2]}");
    return 0;
}

if (args[0] == "patch" && args.Length >= 4)
{
    var map = JsonSerializer.Deserialize<List<Dictionary<string, string>>>(File.ReadAllText(args[2]));
    var byMethod = map.GroupBy(e => e["method"]).ToDictionary(g => g.Key, g => g.ToDictionary(e => e["text"], e => e["ru"]));
    var used = new HashSet<(string, string)>();
    using var mod = ModuleDefinition.ReadModule(args[1], new ReaderParameters { AssemblyResolver = resolver, ReadWrite = false, InMemory = true });
    int replaced = 0;
    foreach (var m in AllMethods(mod))
    {
        if (!byMethod.TryGetValue(MethodKey(m), out var repl)) continue;
        foreach (var ins in m.Body.Instructions)
            if (ins.OpCode == OpCodes.Ldstr && repl.TryGetValue((string)ins.Operand, out var ru))
            {
                used.Add((MethodKey(m), (string)ins.Operand));
                ins.Operand = ru;
                replaced++;
            }
    }
    var unused = map.Where(e => !used.Contains((e["method"], e["text"]))).ToList();
    foreach (var e in unused) Console.Error.WriteLine($"not found: {e["method"]} {JsonSerializer.Serialize(e["text"])}");
    if (unused.Count > 0) return 1;
    mod.Write(args[3]);
    Console.WriteLine($"{replaced} ldstr replaced ({map.Count} map entries) -> {args[3]}");
    return 0;
}

Console.Error.WriteLine("unknown command");
return 2;
