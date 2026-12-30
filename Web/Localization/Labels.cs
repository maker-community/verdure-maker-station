using System.Globalization;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace Web.Localization;

public sealed class Labels
{
    public static readonly string[] Languages = ["zh-CN", "en-US"];
    private readonly Dictionary<string,Dictionary<string,string>> resources;
    private readonly Dictionary<string,Dictionary<string,string>> catalog;
    private readonly Dictionary<string,string> aliases = new(StringComparer.OrdinalIgnoreCase);
    public CityDirectory Cities { get; }

    public Labels(IWebHostEnvironment env, CityDirectory cities)
    {
        Cities = cities;
        string FileText(string name) => File.ReadAllText(Path.Combine(env.ContentRootPath, "Locales", name+".json"));
        resources = Languages.ToDictionary(code => code, code =>
            JsonSerializer.Deserialize<Dictionary<string,string>>(FileText(code))!);
        catalog = JsonSerializer.Deserialize<Dictionary<string,Dictionary<string,string>>>(FileText("catalog.en-US"))!;
        catalog["Cities"] = cities.Known.ToDictionary(x => x.Zh, x => x.En);
        foreach (var (name,terms) in catalog)
            if (name != "Notes")
                foreach (var (key,english) in terms)
                    aliases.TryAdd(english,key);
        aliases["3D printer"] = "3D 打印";
        aliases["soldering"] = "焊";
        aliases["reflow soldering"] = "回流焊";
    }

    public bool English => CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "en";
    public string Culture => English ? "en-US" : "zh-CN";
    public string this[string key] => resources[Culture].GetValueOrDefault(key,key);
    public string City(string key) => Cities.Filter(key).Display(English);

    public string Tool(string term) => English ? catalog["Tools"].GetValueOrDefault(term,term) : term;
    public string Tools(string terms) => string.Join(" · ", terms.Split('·',StringSplitOptions.TrimEntries).Select(Tool));
    public string Note(string text) => English ? catalog["Notes"].GetValueOrDefault(text,text) : text;
    public string SearchLabel(string key)
    {
        if (Cities.Find(key) is { } city) return city.Display(English);
        if (!English) return key;
        foreach (var group in new[] { "Tools","Cities","Regions","Districts","SampleNames" })
            if (catalog[group].TryGetValue(key,out var label)) return label;
        return key;
    }

    // Known terms supplement the original search. Unrecognized input stays verbatim.
    public string? SearchAlias(string input)
    {
        var term = input.Trim();
        if (Cities.Find(term) is { } city) return city.Zh;
        if (aliases.TryGetValue(term,out var alias)) return alias;
        // A full English sample title is place + nickname + workshop type.
        foreach (var (kind,label) in catalog["Kinds"])
        {
            if (!term.EndsWith(" "+label,StringComparison.OrdinalIgnoreCase)) continue;
            var prefix = term[..^(label.Length+1)];
            var split = prefix.LastIndexOf(' ');
            if (split > 0 && aliases.TryGetValue(prefix[..split],out var place)
                && aliases.TryGetValue(prefix[(split+1)..],out var nick) && catalog["Aliases"].ContainsKey(nick))
                return place+nick+kind;
        }
        return null;
    }

    // Only translate known demo templates. Never apply UI labels to a publisher's free text.
    public string Name(Studio item)
    {
        var name = item.Name;
        if (!English || !item.IsSample) return name;
        if (catalog["SampleNames"].TryGetValue(name,out var full)) return full;
        foreach (var (suffix,kind) in catalog["Kinds"])
        {
            if (!name.EndsWith(suffix,StringComparison.Ordinal)) continue;
            var prefix = name[..^suffix.Length];
            foreach (var (alias,nick) in catalog["Aliases"])
            {
                if (!prefix.EndsWith(alias,StringComparison.Ordinal)) continue;
                var key = prefix[..^alias.Length];
                if (catalog["Cities"].TryGetValue(key,out var place) || catalog["Districts"].TryGetValue(key,out place))
                    return $"{place} {nick} {kind}";
            }
        }
        return name;
    }

    private static readonly Regex SampleAddress = new(
        @"^(?<region>[^·]+) · (?<district>[^·]+) · (?<park>\S+)创意园 (?<block>[A-Z]) 座 (?<floor>\d+) 层（模拟）$",
        RegexOptions.NonBacktracking);

    public string Location(Studio item)
    {
        var city = City(item.City);
        if (string.IsNullOrWhiteSpace(item.Area)) return city;
        var raw = $"{city} · {item.Area}";
        if (!item.IsSample) return raw;
        var m = SampleAddress.Match(item.Area);
        if (!m.Success) return raw;
        var region = m.Groups["region"].Value;
        var district = m.Groups["district"].Value;
        if (!English)
            return (item.City == region ? "" : region + " · ") + city + item.Area[region.Length..];
        if (!catalog["Parks"].TryGetValue(m.Groups["park"].Value,out var park)) return raw;
        var neighborhood = catalog["Districts"].GetValueOrDefault(district,City(district));
        var province = item.City == region ? "" : ", "+catalog["Regions"].GetValueOrDefault(region,City(region));
        return $"{city}{province} · {neighborhood} · {park} Creative Park, Building {m.Groups["block"].Value}, Floor {m.Groups["floor"].Value} (sample)";
    }
}
