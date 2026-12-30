using System.Globalization;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace Web.Localization;

public sealed record CityEntry(string Key, string Zh, string? Pinyin, string En)
{
    public string Display(bool english) => english ? En : Zh;
    public string Hint(bool english) => string.Join(" · ",new[] { Zh, Pinyin, En }
        .Where(x => x != null && x != Display(english)).Distinct());
}

public sealed class CityDirectory
{
    private sealed record Translation(string Zh, string Pinyin, string? En, string[]? Aliases);
    private readonly Dictionary<string,CityEntry> index = new(StringComparer.Ordinal);
    public IReadOnlyList<CityEntry> Known { get; }

    public CityDirectory(IWebHostEnvironment env)
    {
        var file = Path.Combine(env.ContentRootPath, "Locales", "cities.json");
        var data = JsonSerializer.Deserialize<Dictionary<string,Translation>>(
            File.ReadAllText(file), new JsonSerializerOptions(JsonSerializerDefaults.Web))!;
        var entries = new List<CityEntry>();
        foreach (var (key,value) in data)
        {
            if (!Regex.IsMatch(key, @"^[a-z][a-z0-9-]{0,31}$") || key.StartsWith("local-"))
                throw new InvalidDataException($"Invalid city key {key}");
            var city = new CityEntry(key,value.Zh,value.Pinyin,value.En ?? value.Pinyin);
            entries.Add(city);
            foreach (var name in new[] { key, city.Zh, value.Pinyin, city.En }.Concat(value.Aliases ?? []))
            {
                var alias = Fold(name);
                if (alias.Length == 0 || (!index.TryAdd(alias,city) && index[alias] != city))
                    throw new InvalidDataException($"Ambiguous city alias {name}");
            }
        }
        Known = entries.OrderBy(c => c.Pinyin,StringComparer.OrdinalIgnoreCase).ToArray();
    }

    // Tones, capitalization, apostrophes and spaces do not distinguish aliases in this directory.
    private static string Fold(string name)
    {
        var normalized = name.Normalize(NormalizationForm.FormD);
        var result = new StringBuilder(normalized.Length);
        foreach (var ch in normalized)
            if (ch is not ('\'' or '’' or '-' or ' ') && CharUnicodeInfo.GetUnicodeCategory(ch) != UnicodeCategory.NonSpacingMark)
                result.Append(char.ToLowerInvariant(ch));
        return result.ToString();
    }

    public CityEntry? Find(string? value) => index.GetValueOrDefault(Fold(Studios.NormalizeCity(value)));

    public CityEntry Resolve(string value)
    {
        var name = Studios.NormalizeCity(value);
        if (Find(name) is { } city) return city;
        // Free-form cities remain publishable. Use a reversible ASCII key until a translation is added.
        var key = name.Length == 0 ? "" : "local-"+Convert.ToHexStringLower(Encoding.UTF8.GetBytes(name));
        return new CityEntry(key,name,null,name);
    }

    public CityEntry Filter(string? input)
    {
        var name = input?.Trim() ?? "";
        if (name.Length is > 6 and <= 102 && name.StartsWith("local-",StringComparison.Ordinal)
            && (name.Length % 2 == 0) && name.AsSpan(6).IndexOfAnyExcept("0123456789abcdef") < 0)
        {
            var decoded = Encoding.UTF8.GetString(Convert.FromHexString(name[6..]));
            if (decoded.Length <= 16 && !decoded.Any(char.IsControl)) return Resolve(decoded);
        }
        return Resolve(name);
    }
}
