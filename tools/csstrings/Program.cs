// List or replace string literals (ldstr) in a .NET assembly, e.g. the game's Assembly-CSharp.dll.
//
//   csstrings list  <in.dll> <out.json>
//       every ldstr as {"method": "Ns.Type::Method", "index": n, "text": "..."}; index = n-th ldstr in that method
//   csstrings patch <in.dll> <map.json> <out.dll> [Managed dir for references]
//       map.json: [{"method": "Ns.Type::Method", "text": "English", "ru": "Русский"}, ...]
//       replaces every ldstr with exactly that text inside that method; fails if an entry matches nothing
//   csstrings wrap  <in.dll> <wrap.json> <out.dll> [Managed dir]
//       wrap.json: {"maps": {"<name>": {"exact": {"English": "Русский"}, "prefix": {"Loyal to ": "…"}}},
//                   "hooks": [{"method": "Ns.Type::Method", "call": "Ns.Type::Callee", "nth": 0, "map": "<name>"}]}
//       adds a static string->string method per map (case-insensitive exact match, then prefix; else unchanged)
//       and inserts a call to it right before the nth call of "call" inside "method", so the string argument
//       on top of the stack (e.g. of TMP_Text.set_text) is translated; with "after": true, right after that call
//       (and its castclass), so its string result is translated. For text built at run time from game data.
//   csstrings il    <in.dll> <type substring>
//       prints the IL of every method of matching types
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

if (args.Length < 3) { Console.Error.WriteLine("usage: csstrings list <in.dll> <out.json> | patch <in.dll> <map.json> <out.dll> [managed dir] | wrap <in.dll> <wrap.json> <out.dll> [managed dir] | il <in.dll> <type>"); return 2; }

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

if (args[0] == "il")
{
    // csstrings il <in.dll> <Type full name substring> — print IL of every method of matching types
    using var mod = ModuleDefinition.ReadModule(args[1], new ReaderParameters { AssemblyResolver = resolver });
    foreach (var t in mod.GetTypes().Where(t => t.FullName.Contains(args[2])))
        foreach (var m in t.Methods.Where(m => m.HasBody))
        {
            Console.WriteLine($"== {MethodKey(m)}");
            foreach (var ins in m.Body.Instructions) Console.WriteLine($"   {ins}");
        }
    return 0;
}

if (args[0] == "wrap" && args.Length >= 4)
{
    var root = JsonDocument.Parse(File.ReadAllText(args[2])).RootElement;
    using var mod = ModuleDefinition.ReadModule(args[1], new ReaderParameters { AssemblyResolver = resolver, InMemory = true });
    // reuse the module's own references to mscorlib (importing from the running .NET would point to the wrong corlib)
    MethodReference FindRef(string fullName)
    {
        foreach (var m in AllMethods(mod))
            foreach (var ins in m.Body.Instructions)
                if (ins.Operand is MethodReference r && r.FullName == fullName) return r;
        throw new Exception("no reference in module: " + fullName);
    }
    var strEquals = FindRef("System.Boolean System.String::Equals(System.String,System.String,System.StringComparison)");
    var strStarts = FindRef("System.Boolean System.String::StartsWith(System.String)");
    var strSub = FindRef("System.String System.String::Substring(System.Int32)");
    var strConcat = FindRef("System.String System.String::Concat(System.String,System.String)");
    const int OrdinalIgnoreCase = 5;

    MethodDefinition MakeMap(TypeDefinition owner, string name, JsonElement map)
    {
        var md = new MethodDefinition("RuMap_" + name, MethodAttributes.Private | MethodAttributes.Static | MethodAttributes.HideBySig, mod.TypeSystem.String);
        md.Parameters.Add(new ParameterDefinition("s", ParameterAttributes.None, mod.TypeSystem.String));
        var il = md.Body.GetILProcessor();
        var tail = il.Create(OpCodes.Ldarg_0);
        il.Append(il.Create(OpCodes.Ldarg_0));
        il.Append(il.Create(OpCodes.Brfalse, tail));
        int n = 0;
        if (map.TryGetProperty("exact", out var exact))
            foreach (var kv in exact.EnumerateObject())
            {
                var next = il.Create(OpCodes.Nop);
                il.Append(il.Create(OpCodes.Ldarg_0));
                il.Append(il.Create(OpCodes.Ldstr, kv.Name));
                il.Append(il.Create(OpCodes.Ldc_I4, OrdinalIgnoreCase));
                il.Append(il.Create(OpCodes.Call, strEquals));
                il.Append(il.Create(OpCodes.Brfalse, next));
                il.Append(il.Create(OpCodes.Ldstr, kv.Value.GetString()));
                il.Append(il.Create(OpCodes.Ret));
                il.Append(next);
                n++;
            }
        if (map.TryGetProperty("prefix", out var prefix))
            foreach (var kv in prefix.EnumerateObject())
            {
                var next = il.Create(OpCodes.Nop);
                il.Append(il.Create(OpCodes.Ldarg_0));
                il.Append(il.Create(OpCodes.Ldstr, kv.Name));
                il.Append(il.Create(OpCodes.Callvirt, strStarts));
                il.Append(il.Create(OpCodes.Brfalse, next));
                il.Append(il.Create(OpCodes.Ldstr, kv.Value.GetString()));
                il.Append(il.Create(OpCodes.Ldarg_0));
                il.Append(il.Create(OpCodes.Ldc_I4, kv.Name.Length));
                il.Append(il.Create(OpCodes.Callvirt, strSub));
                il.Append(il.Create(OpCodes.Call, strConcat));
                il.Append(il.Create(OpCodes.Ret));
                il.Append(next);
                n++;
            }
        il.Append(tail);
        il.Append(il.Create(OpCodes.Ret));
        owner.Methods.Add(md);
        Console.WriteLine($"{owner.FullName}::{md.Name}: {n} entries");
        return md;
    }

    var maps = root.GetProperty("maps");
    var made = new Dictionary<(string, string), MethodDefinition>();
    int hooked = 0;
    foreach (var h in root.GetProperty("hooks").EnumerateArray())
    {
        var key = h.GetProperty("method").GetString();
        var callee = h.GetProperty("call").GetString();
        var nth = h.GetProperty("nth").GetInt32();
        var mapName = h.GetProperty("map").GetString();
        var m = AllMethods(mod).FirstOrDefault(x => MethodKey(x) == key) ?? throw new Exception("method not found: " + key);
        var calls = m.Body.Instructions.Where(i => (i.OpCode == OpCodes.Call || i.OpCode == OpCodes.Callvirt)
            && i.Operand is MethodReference r && $"{r.DeclaringType.FullName}::{r.Name}" == callee).ToList();
        if (nth >= calls.Count) throw new Exception($"{key}: only {calls.Count} calls of {callee}");
        var target = calls[nth];
        var after = h.TryGetProperty("after", out var af) && af.GetBoolean();
        // "after": translate the callee's result instead of its last argument (skipping a castclass to string)
        var anchor = after && target.Next?.OpCode == OpCodes.Castclass ? target.Next : target;
        var near = after ? anchor.Next : target.Previous;
        if (near?.Operand is MethodReference pr && pr.Name.StartsWith("RuMap_")) throw new Exception($"{key}: already wrapped");
        if (!made.TryGetValue((m.DeclaringType.FullName, mapName), out var md))
            made[(m.DeclaringType.FullName, mapName)] = md = MakeMap(m.DeclaringType, mapName, maps.GetProperty(mapName));
        var call = Instruction.Create(OpCodes.Call, md);
        if (after) m.Body.GetILProcessor().InsertAfter(anchor, call);
        else m.Body.GetILProcessor().InsertBefore(target, call);
        Console.WriteLine($"{key}: {(after ? "result of" : "argument of")} {callee} #{nth} (`{(after ? anchor : call.Previous)}`) wrapped with {md.Name}");
        hooked++;
    }
    mod.Write(args[3]);
    Console.WriteLine($"{hooked} hooks -> {args[3]}");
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
