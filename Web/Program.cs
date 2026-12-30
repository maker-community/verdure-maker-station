using Web.Endpoints;
using Microsoft.AspNetCore.Localization;
using Microsoft.AspNetCore.DataProtection;
using Web.Infrastructure;
using Web.Localization;
using Web.Media;
using Microsoft.EntityFrameworkCore;
using MudBlazor.Services;
using Web;
using Web.Components;

var builder = WebApplication.CreateBuilder(args);
var pg = builder.Configuration.GetConnectionString("station");
if (string.IsNullOrWhiteSpace(pg)) throw new InvalidOperationException("Set ConnectionStrings__station or run docker/start.ps1.");
var cs = new Npgsql.NpgsqlConnectionStringBuilder(pg);
if (cs.Host?.EndsWith(".postgres.database.azure.com", StringComparison.OrdinalIgnoreCase) == true
    && cs.SslMode != Npgsql.SslMode.VerifyFull)
    throw new InvalidOperationException("Azure PostgreSQL requires SSL Mode=VerifyFull in this application.");
builder.Services.AddDbContextFactory<StationDb>(o => o.UseNpgsql(pg, p => {
    if (builder.Configuration.GetValue<bool>("Database:Spatial")) p.UseNetTopologySuite();
}));
builder.Services.AddScoped<Accounts>();
builder.Services.AddScoped<Studios>();
builder.Services.AddHostedService<ReviewMailer>();
builder.Services.AddRazorComponents().AddInteractiveServerComponents();
builder.Services.AddMudServices();
builder.Services.AddCascadingAuthenticationState();

builder.Services.AddResponseCompression(o => o.EnableForHttps = true);
builder.AddStationIdentity();
builder.Services.AddSingleton<CityDirectory>();
builder.Services.AddSingleton<Labels>();
builder.Services.AddSingleton<Covers>();
builder.Services.Configure<Microsoft.AspNetCore.Http.Features.FormOptions>(o => o.MultipartBodyLengthLimit = 6_291_456);
if (builder.Configuration["KeysDirectory"] is { Length: > 0 } keys)
    builder.Services.AddDataProtection().PersistKeysToFileSystem(new DirectoryInfo(keys)).SetApplicationName("MakerStation");
var app = builder.Build();
await using (var scope = app.Services.CreateAsyncScope())
    await scope.ServiceProvider.GetRequiredService<Studios>().Initialize();

app.UseWhen(ctx => ctx.Request.Path == "/" || ctx.Request.Path.StartsWithSegments("/api")
    || ctx.Request.Path.StartsWithSegments("/studios"), branch => branch.UseResponseCompression());
app.UseRequestLocalization(new RequestLocalizationOptions()
    .SetDefaultCulture("zh-CN").AddSupportedCultures([.. Labels.Languages, "en", "zh"])
    .AddSupportedUICultures([.. Labels.Languages, "en", "zh"]));
app.UseRouting();
app.UseAuthentication();
app.Use(async (ctx,next) => {
    if (ctx.User.Identity?.IsAuthenticated == true && !ctx.Request.Path.StartsWithSegments("/_framework"))
        ctx.Response.Headers.CacheControl = "private,no-store";
    await next();
});
app.UseAuthorization();

app.UseAntiforgery();
app.MapStationIdentity();
app.MapStationEndpoints();
app.MapStaticAssets();
app.MapRazorComponents<App>().AddInteractiveServerRenderMode();
app.Run();
