namespace Web;

public static class Shortlist
{
    const string Key = "station.saved";
    public static int[] Read(HttpRequest request) =>
        (request.Cookies[Key] ?? "").Split('.').Select(s => int.TryParse(s, out var id) ? id : 0)
            .Where(id => id > 0).Distinct().Take(60).ToArray();

    public static void Update(HttpContext ctx, int id, bool add)
    {
        var ids = Read(ctx.Request).Where(x => x != id);
        if (add) ids = ids.Prepend(id);
        ctx.Response.Cookies.Append(Key, string.Join(".", ids.Take(60)), new CookieOptions {
            MaxAge = TimeSpan.FromDays(365), HttpOnly = true, SameSite = SameSiteMode.Lax,
            Secure = ctx.Request.IsHttps, Path = "/"
        });
    }
}
