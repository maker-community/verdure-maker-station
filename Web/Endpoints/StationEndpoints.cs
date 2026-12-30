using Microsoft.AspNetCore.Antiforgery;
using Microsoft.AspNetCore.Localization;
using Microsoft.EntityFrameworkCore;
using Web.Localization;
using Web.Media;

namespace Web.Endpoints;

public static class StationEndpoints
{
    public static void MapStationEndpoints(this WebApplication app)
    {
        app.MapGet("/health", () => Results.Ok("ready"));
        app.MapPost("/saved/{id:int}", async (int id, HttpContext ctx, IAntiforgery csrf, Accounts accounts) =>
        {
            if (id < 1 || !await csrf.IsRequestValidAsync(ctx)) return Results.BadRequest();
            var form = await ctx.Request.ReadFormAsync();
            await accounts.Save(ctx, id, form["save"] == "yes");
            var url = form["returnTo"].ToString();
            return Results.LocalRedirect(Microsoft.AspNetCore.Http.HttpResults.RedirectHttpResult.IsLocalUrl(url) ? url : "/saved");
        });
        app.MapPost("/preferences", async (HttpContext ctx, IAntiforgery csrf) =>
        {
            if (!await csrf.IsRequestValidAsync(ctx)) return Results.BadRequest();
            var form = await ctx.Request.ReadFormAsync();
            string language = form["language"].ToString(), theme = form["theme"].ToString();
            if (!Labels.Languages.Contains(language) || theme is not ("light" or "dark" or "auto")) return Results.BadRequest();
            var options = new CookieOptions { MaxAge = TimeSpan.FromDays(365), HttpOnly = true,
                SameSite = SameSiteMode.Lax, Secure = ctx.Request.IsHttps, Path = "/" };
            ctx.Response.Cookies.Append(CookieRequestCultureProvider.DefaultCookieName,
                CookieRequestCultureProvider.MakeCookieValue(new RequestCulture(language)), options);
            ctx.Response.Cookies.Append("station.theme", theme, options);
            var url = form["returnTo"].ToString();
            return Results.LocalRedirect(Microsoft.AspNetCore.Http.HttpResults.RedirectHttpResult.IsLocalUrl(url) ? url : "/");
        });
        app.MapPost("/review/{id:int}", async (int id, HttpContext ctx, IAntiforgery csrf, Studios studios) =>
        {
            if (!await csrf.IsRequestValidAsync(ctx)) return Results.BadRequest();
            var form = await ctx.Request.ReadFormAsync();
            if (!int.TryParse(form["version"],out var version)) return Results.BadRequest();
            var action = form["action"].ToString();
            var status = await studios.Decide(ctx.User,id,version,action,form["note"]);
            if (status == 403 || status == 404) return Results.StatusCode(status);
            var owner = action == "withdraw";
            var dest = owner ? "/profile" : "/admin";
            var back = form["back"].ToString();
            if (back.StartsWith(dest+"?",StringComparison.Ordinal) && !back.Contains('#')) dest = back;
            var result = status == 200 ? "ok" : status == 409 ? "stale" : "reason";
            return Results.LocalRedirect(Microsoft.AspNetCore.WebUtilities.QueryHelpers.AddQueryString(dest,"result",result));
        }).RequireAuthorization();
        app.MapPost("/review/retry", async (HttpContext ctx, IAntiforgery csrf, IDbContextFactory<StationDb> factory) =>
        {
            if (!await csrf.IsRequestValidAsync(ctx)) return Results.BadRequest();
            await using var db = await factory.CreateDbContextAsync();
            await db.ReviewEvents.Where(e => e.MailState == "failed").ExecuteUpdateAsync(x =>
                x.SetProperty(e=>e.MailState,"queued").SetProperty(e=>e.Attempts,0).SetProperty(e=>e.NextTry,DateTime.UtcNow));
            return Results.Redirect("/admin?result=queued");
        }).RequireAuthorization(Web.Infrastructure.StationRoles.AdminOnly);
        app.MapGet("/media/{id:int}/{variant}", async (int id, string variant, Covers covers,
            HttpContext ctx, IDbContextFactory<StationDb> factory) =>
        {
            if (variant is not ("thumb" or "full")) return Results.NotFound();
            await using var db = await factory.CreateDbContextAsync();
            Guid? owner = ctx.User.Identity?.IsAuthenticated == true ? Accounts.Id(ctx.User) : null;
            var admin = ctx.User.IsInRole("Admin");
            var item = await db.Studios.AsNoTracking().SingleOrDefaultAsync(s => s.Id == id &&
                (s.Visible || admin || (owner != null && s.OwnerId == owner)));
            if (item == null || !covers.Exists(item)) return Results.NotFound();
            ctx.Response.Headers.CacheControl = "private, no-cache";
            ctx.Response.Headers.XContentTypeOptions = "nosniff";
            return Results.File(covers.FileFor(item,variant), "image/webp",
                lastModified: File.GetLastWriteTimeUtc(covers.FileFor(item,variant)));
        });
        app.MapGet("/api/cities", async (Studios svc, HttpContext ctx) =>
        {
            ctx.Response.Headers.CacheControl = "no-store";
            return (await svc.Cities()).Select(c => new { c.Key, c.Zh, c.Pinyin, c.En });
        });
        app.MapGet("/api/studios", async (Studios svc, Web.Localization.CityDirectory cities, HttpContext ctx, string? q, string? city, int? page, string? sort, string? type) =>
        {
            var result = await svc.Search(q,city,page ?? 1,type,sort);
            ctx.Response.Headers["X-Total-Count"] = result.Total.ToString();
            ctx.Response.Headers["X-Page"] = result.Page.ToString();
            ctx.Response.Headers.CacheControl = "no-store";
            return result.Items.Select(s => new { s.Id, s.Name, s.City, CityKey = s.CityKey ?? cities.Resolve(s.City).Key, s.Area, s.Tools, s.Price, s.IsSample, s.PublishedAt });
        });
    }
}
