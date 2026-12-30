using System.Security.Claims;
using Microsoft.EntityFrameworkCore;

namespace Web;

public sealed class Accounts(IDbContextFactory<StationDb> factory)
{
    public static Guid Id(ClaimsPrincipal principal) =>
        Guid.Parse(principal.FindFirstValue(ClaimTypes.NameIdentifier) ?? throw new InvalidOperationException("Missing local account"));

    public const string SessionClaim = "station_session";

    public async Task<bool> Active(ClaimsPrincipal principal)
    {
        if (!Guid.TryParse(principal.FindFirstValue(SessionClaim),out var session)) return false;
        var user = Id(principal);
        await using var db = await factory.CreateDbContextAsync();
        var roles = await (from login in db.StationSessions
                           join account in db.StationUsers on login.UserId equals account.Id
                           where login.Id == session && login.UserId == user && login.ExpiresAt > DateTime.UtcNow
                           select account.Roles).SingleOrDefaultAsync();
        return roles != null && roles.SequenceEqual(principal.FindAll(ClaimTypes.Role).Select(c => c.Value));
    }

    public async Task EndSession(ClaimsPrincipal principal)
    {
        if (!Guid.TryParse(principal.FindFirstValue(SessionClaim),out var session)) return;
        await using var db = await factory.CreateDbContextAsync();
        await db.StationSessions.Where(s => s.Id == session).ExecuteDeleteAsync();
    }

    public async Task<(StationUser User, StationSession Session)> Sync(ClaimsPrincipal claims, string issuer, string[] roles, CancellationToken ct)
    {
        var sub = claims.FindFirstValue("sub");
        if (string.IsNullOrWhiteSpace(sub)) throw new InvalidOperationException("Missing subject");
        var username = claims.FindFirstValue("preferred_username") ?? sub;
        var name = claims.FindFirstValue("name") ?? claims.FindFirstValue("given_name") ?? username;
        var email = claims.FindFirstValue("email");
        var verified = !string.IsNullOrWhiteSpace(email) && bool.TryParse(claims.FindFirstValue("email_verified"),out var ok) && ok;
        await using var db = await factory.CreateDbContextAsync(ct);
        await using var transaction = await db.Database.BeginTransactionAsync(ct);
        var result = await db.StationUsers.FromSql($"""
            INSERT INTO "StationUsers" ("Id","Issuer","Subject","UserName","DisplayName","Email","EmailVerified","Roles")
            VALUES ({Guid.NewGuid()},{issuer},{sub},{username},{name},{email},{verified},{roles})
            ON CONFLICT ("Issuer","Subject") DO UPDATE SET
              "UserName"=EXCLUDED."UserName", "DisplayName"=EXCLUDED."DisplayName", "Email"=EXCLUDED."Email",
              "EmailVerified"=EXCLUDED."EmailVerified", "Roles"=EXCLUDED."Roles", "LastLoginAt"=clock_timestamp()
            RETURNING *
            """).AsNoTracking().ToListAsync(ct);
        var user = result.Single();
        var session = new StationSession { Id = Guid.NewGuid(), UserId = user.Id, ExpiresAt = DateTime.UtcNow.AddMinutes(15) };
        await db.StationSessions.Where(s => s.ExpiresAt <= DateTime.UtcNow).ExecuteDeleteAsync(ct);
        db.StationSessions.Add(session);
        await db.SaveChangesAsync(ct);
        await transaction.CommitAsync(ct);
        return (user,session);
    }

    public async Task<StationUser> Get(Guid id)
    {
        await using var db = await factory.CreateDbContextAsync();
        return await db.StationUsers.AsNoTracking().SingleAsync(u => u.Id == id);
    }

    public sealed record DirectoryEntry(Guid Id, string UserName, string Name, string[] Roles, DateTime LastLogin, int Total, int Pending);
    public async Task<PageSet<DirectoryEntry>> Directory(string? q, int page)
    {
        await using var db = await factory.CreateDbContextAsync();
        var users = db.StationUsers.AsNoTracking();
        if (!string.IsNullOrWhiteSpace(q))
        {
            var key = q.Trim().ToLowerInvariant();
            users = Guid.TryParse(key,out var id) ? users.Where(u=>u.Id == id)
                : users.Where(u=>u.UserName.ToLower().Contains(key) || u.DisplayName.ToLower().Contains(key));
        }
        return await Studios.Slice(users.OrderByDescending(u=>u.LastLoginAt).ThenBy(u=>u.Id)
            .Select(u=>new DirectoryEntry(u.Id,u.UserName,u.DisplayName,u.Roles,u.LastLoginAt,
                db.Studios.Count(s=>s.OwnerId == u.Id),db.Studios.Count(s=>s.OwnerId == u.Id && s.State=="pending"))),page,20);
    }

    public async Task<PageSet<Studio>> Listings(Guid id, int page)
    {
        await using var db = await factory.CreateDbContextAsync();
        return await Studios.Slice(db.Studios.AsNoTracking().Where(s => s.OwnerId == id).OrderByDescending(s => s.UpdatedAt).ThenByDescending(s => s.Id),page,12);
    }

    public async Task<int[]> Saved(HttpContext ctx, int[] ids)
    {
        if (ctx.User.Identity?.IsAuthenticated != true) return Shortlist.Read(ctx.Request);
        var user = Id(ctx.User);
        await using var db = await factory.CreateDbContextAsync(ctx.RequestAborted);
        return await db.SavedStudios.Where(x => x.UserId == user && ids.Contains(x.StudioId))
            .Select(x => x.StudioId).ToArrayAsync(ctx.RequestAborted);
    }

    public async Task Save(HttpContext ctx, int id, bool save)
    {
        if (ctx.User.Identity?.IsAuthenticated != true) { Shortlist.Update(ctx,id,save); return; }
        var user = Id(ctx.User);
        await using var db = await factory.CreateDbContextAsync(ctx.RequestAborted);
        if (save)
            await db.Database.ExecuteSqlAsync($"""
                INSERT INTO "SavedStudios" ("UserId","StudioId")
                SELECT {user},"Id" FROM "Studios" WHERE "Id"={id} AND "Visible"
                ON CONFLICT ("UserId","StudioId") DO NOTHING
                """,ctx.RequestAborted);
        else
            await db.SavedStudios.Where(x => x.UserId == user && x.StudioId == id).ExecuteDeleteAsync(ctx.RequestAborted);
    }
}
