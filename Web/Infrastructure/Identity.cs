using System.Security.Claims;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Authentication.OpenIdConnect;
using Microsoft.AspNetCore.Antiforgery;
using Microsoft.IdentityModel.JsonWebTokens;
using Microsoft.IdentityModel.Tokens;

namespace Web.Infrastructure;

public static class Identity
{
    const string Scheme = CookieAuthenticationDefaults.AuthenticationScheme;
    const string Provider = "oidc";

    public static void AddStationIdentity(this WebApplicationBuilder builder)
    {
        var config = builder.Configuration.GetSection("Oidc");
        var authority = new Uri(config["Authority"] ?? throw new InvalidOperationException("Oidc__Authority is required."));
        if (string.IsNullOrEmpty(config["ClientId"]) || string.IsNullOrEmpty(config["ClientSecret"]))
            throw new InvalidOperationException("Configure an OIDC confidential client.");
        var local = authority.IsLoopback && authority.Scheme == Uri.UriSchemeHttp;
        if (!local && authority.Scheme != Uri.UriSchemeHttps)
            throw new InvalidOperationException("Only loopback Keycloak issuers can use HTTP.");

        builder.Services.AddSingleton(new StationRoles(builder.Configuration));
        builder.Services.AddAuthorization(options => {
            options.AddPolicy(StationRoles.AdminOnly, policy => policy.RequireRole("Admin"));
        });
        builder.Services.AddAuthentication(Scheme)
            .AddCookie(Scheme, o => {
                o.Cookie.Name = "Verdure.MakerStation.v2";
                o.Cookie.SecurePolicy = local ? CookieSecurePolicy.SameAsRequest : CookieSecurePolicy.Always;
                o.LoginPath = "/login";
                o.Events.OnValidatePrincipal = async ctx => {
                    if (ctx.Request.Path.StartsWithSegments("/_framework") || ctx.Request.Path.StartsWithSegments("/_content")
                        || ctx.Request.Path.StartsWithSegments("/studios") && Path.HasExtension(ctx.Request.Path.Value)) return;
                    if (!await ctx.HttpContext.RequestServices.GetRequiredService<Accounts>().Active(ctx.Principal!))
                    {
                        ctx.RejectPrincipal();
                        await ctx.HttpContext.SignOutAsync(Scheme);
                    }
                };
                o.Events.OnRedirectToLogin = ctx => {
                    if (ctx.Request.Path.StartsWithSegments("/api")) ctx.Response.StatusCode = StatusCodes.Status401Unauthorized;
                    else ctx.Response.Redirect(ctx.RedirectUri);
                    return Task.CompletedTask;
                };
                o.Events.OnRedirectToAccessDenied = ctx => {
                    if (ctx.Request.Path.StartsWithSegments("/api")) ctx.Response.StatusCode = StatusCodes.Status403Forbidden;
                    else ctx.Response.Redirect(ctx.RedirectUri);
                    return Task.CompletedTask;
                };
                o.AccessDeniedPath = "/denied";
                o.SlidingExpiration = false;
                o.ExpireTimeSpan = TimeSpan.FromMinutes(15);
            })
            .AddOpenIdConnect(Provider, o => {
                o.Authority = authority.AbsoluteUri.TrimEnd('/');
                o.MetadataAddress = config["MetadataAddress"];
                o.RequireHttpsMetadata = !local;
                o.ClientId = config["ClientId"];
                o.ClientSecret = config["ClientSecret"];
                o.SignInScheme = Scheme;
                o.SignOutScheme = Scheme;
                o.ResponseType = "code";
                o.ResponseMode = "query";
                o.UsePkce = true;
                o.MapInboundClaims = false;
                o.Scope.Clear();
                foreach (var scope in new[] { "openid","profile","email" }) o.Scope.Add(scope);
                o.SaveTokens = true;
                o.GetClaimsFromUserInfoEndpoint = true;
                o.ClaimActions.MapUniqueJsonKey("preferred_username","preferred_username");
                o.ClaimActions.MapUniqueJsonKey("email_verified","email_verified");
                o.TokenValidationParameters.ValidIssuer = o.Authority;
                o.TokenValidationParameters.NameClaimType = "preferred_username";
                if (local)
                {
                    o.CorrelationCookie.SameSite = o.NonceCookie.SameSite = SameSiteMode.Lax;
                    o.CorrelationCookie.SecurePolicy = o.NonceCookie.SecurePolicy = CookieSecurePolicy.SameAsRequest;
                }
                o.Events.OnRedirectToIdentityProvider = ctx => {
                    ctx.ProtocolMessage.UiLocales = System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "en" ? "en" : "zh-CN";
                    return Task.CompletedTask;
                };
                o.Events.OnTicketReceived = CompleteLogin;
                o.Events.OnRemoteFailure = ctx => {
                    ctx.HandleResponse();
                    ctx.Response.Redirect("/access");
                    return Task.CompletedTask;
                };
            });
    }

    // The reference clients read resource_access from Keycloak's access token.
    // Here it is received directly at the server during the authorization code exchange.
    static async Task CompleteLogin(TicketReceivedContext ctx)
    {
        var claims = ctx.Principal!;
        var props = ctx.Properties!;
        var options = (OpenIdConnectOptions)ctx.Options;
        var ct = ctx.HttpContext.RequestAborted;
        try
        {
            var config = await options.ConfigurationManager!.GetConfigurationAsync(ct);
            var issuer = options.Authority!;
            if (config.Issuer != issuer) throw new SecurityTokenInvalidIssuerException();
            var client = options.ClientId!;
            var sub = claims.FindFirstValue("sub");
            var validation = await new JsonWebTokenHandler().ValidateTokenAsync(props.GetTokenValue("access_token"),
                new TokenValidationParameters {
                    ValidIssuer = issuer, IssuerSigningKeys = config.SigningKeys, ValidateIssuerSigningKey = true,
                    ValidateLifetime = true, ClockSkew = TimeSpan.FromSeconds(30),
                    // Keycloak's aud often names a resource server (e.g. account). azp identifies this client.
                    AudienceValidator = (_, token, _) => token is JsonWebToken jwt &&
                        jwt.TryGetPayloadValue<string>("azp", out var azp) && azp == client
                });
            if (!validation.IsValid || string.IsNullOrEmpty(sub) ||
                validation.ClaimsIdentity.FindFirst("sub")?.Value != sub)
                throw new SecurityTokenValidationException("Invalid access token binding.");
            var roles = ctx.HttpContext.RequestServices.GetRequiredService<StationRoles>().Read(validation.ClaimsIdentity,client);
            var (account,session) = await ctx.HttpContext.RequestServices.GetRequiredService<Accounts>().Sync(claims,issuer,roles,ct);

            // Rebuild the session from trusted fields. Never accept a local id or arbitrary role from the browser.
            var identity = new ClaimsIdentity(Scheme);
            identity.AddClaim(new Claim(Accounts.SessionClaim, session.Id.ToString()));
            identity.AddClaim(new Claim(ClaimTypes.NameIdentifier,account.Id.ToString()));
            identity.AddClaim(new Claim(ClaimTypes.Name,account.DisplayName));
            foreach (var role in roles) identity.AddClaim(new Claim(ClaimTypes.Role,role));
            ctx.Principal = new ClaimsPrincipal(identity);
            var idToken = props.GetTokenValue("id_token")!;
            props.StoreTokens([new AuthenticationToken { Name = "id_token", Value = idToken }]);
            props.ExpiresUtc = new DateTimeOffset(session.ExpiresAt);
            props.AllowRefresh = false;
        }
        catch (Exception error) when (!ct.IsCancellationRequested)
        {
            ctx.HttpContext.RequestServices.GetRequiredService<ILogger<Accounts>>()
                .LogError("Keycloak sign-in failed before session creation ({FailureType}).",error.GetType().Name);
            ctx.HandleResponse();
            ctx.Response.Redirect("/access");
        }
    }

    public static void MapStationIdentity(this WebApplication app)
    {
        app.MapGet("/login", (string? returnUrl) =>
        {
            var target = returnUrl is "/admin" or "/publish" or "/profile" or "/saved" ? returnUrl : "/profile";
            if (returnUrl?.StartsWith("/studios/",StringComparison.Ordinal) == true &&
                int.TryParse(returnUrl.AsSpan(9),out var studio) && studio > 0)
                target = $"/studios/{studio}";
            if (returnUrl?.StartsWith("/admin?",StringComparison.Ordinal) == true &&
                Microsoft.AspNetCore.Http.HttpResults.RedirectHttpResult.IsLocalUrl(returnUrl))
                target = returnUrl;
            return Results.Challenge(new AuthenticationProperties { RedirectUri = target }, [Provider]);
        });
        app.MapPost("/session/logout", async (HttpContext ctx, IAntiforgery csrf, Accounts accounts) =>
        {
            if (!await csrf.IsRequestValidAsync(ctx)) return Results.BadRequest();
            await accounts.EndSession(ctx.User);
            return Results.SignOut(new AuthenticationProperties { RedirectUri = "/" }, [Provider, Scheme]);
        }).RequireAuthorization();
        app.MapGet("/api/me", async (HttpContext ctx, Accounts accounts) => {
            ctx.Response.Headers.CacheControl = "private,no-store";
            var u = await accounts.Get(Accounts.Id(ctx.User));
            return Results.Ok(new { u.Id, u.UserName, u.DisplayName, u.Email, u.EmailVerified, u.Roles, u.CreatedAt, u.LastLoginAt });
        }).RequireAuthorization();
    }
}
