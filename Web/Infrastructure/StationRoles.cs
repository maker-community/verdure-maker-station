using System.Security.Claims;
using System.Text.Json;

namespace Web.Infrastructure;

// Only explicitly mapped roles may grant review privileges.
public sealed class StationRoles
{
    public const string AdminOnly = "AdminOnly";
    private readonly Dictionary<string,string> clientRoles = new(StringComparer.OrdinalIgnoreCase)
    {
        ["admin"] = "Admin", ["administrator"] = "Admin", ["user"] = "User", ["client"] = "User"
    };
    private readonly Dictionary<string,string> realmRoles = new(StringComparer.Ordinal);

    public StationRoles(IConfiguration configuration)
    {
        var oidc = configuration.GetSection("Oidc");
        foreach (var entry in oidc.GetSection("RoleMapping").GetChildren())
        {
            if (entry.Value is not ("Admin" or "User" or "Ignore"))
                throw new InvalidOperationException("Oidc:RoleMapping accepts Admin, User or Ignore.");
            if (entry.Value == "Ignore") clientRoles.Remove(entry.Key);
            else clientRoles[entry.Key] = entry.Value;
        }
        // A realm may be shared by unrelated products. Do not inherit a global admin role by accident.
        foreach (var role in new[] { "Admin", "User" })
        {
            var source = oidc["Realm"+role+"Role"]?.Trim();
            if (string.IsNullOrEmpty(source)) continue;
            if (source is "offline_access" or "uma_authorization" || source.StartsWith("default-roles-"))
                throw new InvalidOperationException("Default Keycloak roles cannot grant site access.");
            if (!realmRoles.TryAdd(source,role)) throw new InvalidOperationException("Realm role mapping conflict.");
        }
    }

    public string[] Read(ClaimsIdentity verified, string clientId)
    {
        var result = new HashSet<string>(StringComparer.Ordinal);
        void Add(string claim, Dictionary<string,string> map, string? scope)
        {
            var raw = verified.FindFirst(claim)?.Value;
            if (string.IsNullOrEmpty(raw) || map.Count == 0) return;
            using var doc = JsonDocument.Parse(raw);
            var container = doc.RootElement;
            if (scope != null && !container.TryGetProperty(scope,out container)) return;
            if (!container.TryGetProperty("roles",out var roles)) return;
            foreach (var r in roles.EnumerateArray())
                if (r.ValueKind == JsonValueKind.String && map.TryGetValue(r.GetString()!,out var mapped))
                    result.Add(mapped);
        }
        Add("resource_access",clientRoles,clientId);
        Add("realm_access",realmRoles,null);
        // The caller has validated issuer, client and subject. Membership is local to this site.
        if (result.Count == 0) return ["User"];
        return result.Order(StringComparer.Ordinal).ToArray();
    }
}
