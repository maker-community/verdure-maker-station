using Microsoft.EntityFrameworkCore;
using System.Security.Claims;

namespace Web;

public sealed partial class Studios
{
    public static readonly string[] States = ["pending","published","returned","offline"];
    public static string Label(string code) => code switch {
        "pending" => "待审核", "published" => "已上线", "returned" => "需修改", "offline" => "已下线",
        "submit" => "提交审核", "resubmit" => "重新提交", "approve" => "通过并上线", "return" => "退回修改",
        "remove" => "下线", "withdraw" => "撤回", "restore" => "恢复示例", _ => code
    };
    public async Task<Desk> Queue(string state, string? search, int page, Guid? owner)
    {
        await using var db = await factory.CreateDbContextAsync();
        var source = db.Studios.AsNoTracking();
        if (owner.HasValue) source = source.Where(s => s.OwnerId == owner);
        var counts = await source.GroupBy(x => x.State).Select(g => new { State=g.Key, N=g.Count() })
            .ToDictionaryAsync(x=>x.State,x=>x.N);
        var deadline = DateTime.UtcNow.AddHours(-48);
        var overdue = await source.CountAsync(s => s.State == "pending" && s.SubmittedAt < deadline);
        var failed = await db.ReviewEvents.CountAsync(x => x.MailState == "failed");
        var waiting = await db.ReviewEvents.CountAsync(x => x.MailState == "queued");
        var rows = from studio in source
                   join user in db.StationUsers on studio.OwnerId equals user.Id into authors
                   from author in authors.DefaultIfEmpty()
                   where studio.State == state
                   select new { S=studio, Publisher=author.UserName };
        if (!string.IsNullOrWhiteSpace(search))
        {
            var q = search.Trim().ToLowerInvariant();
            if (q.StartsWith('#') && int.TryParse(q[1..],out int id)) rows = rows.Where(x => x.S.Id == id);
            else
            {
                var alias = labels.SearchAlias(q)?.ToLowerInvariant();
                rows = rows.Where(x => x.S.Name.ToLower().Contains(q) || x.S.City.ToLower().Contains(q)
                   || x.Publisher.ToLower().Contains(q) || (alias != null &&
                        (x.S.Name.ToLower().Contains(alias) || x.S.City.ToLower().Contains(alias))));
            }
        }
        var ordered = state == "pending" ? rows.OrderBy(x => x.S.SubmittedAt).ThenBy(x => x.S.Id)
            : rows.OrderByDescending(x => x.S.UpdatedAt).ThenByDescending(x => x.S.Id);
        var slice = await Slice(ordered.Select(x => new ReviewRow(x.S,x.Publisher)), page,12);
        return new(slice, counts, overdue, failed, waiting);
    }

    public async Task<PageSet<LogRow>> History(int id, int page)
    {
        await using var db = await factory.CreateDbContextAsync();
        var events = from e in db.ReviewEvents.AsNoTracking()
                     join user in db.StationUsers on e.ActorId equals user.Id
                     where e.StudioId == id
                     orderby e.Version descending
                     select new LogRow(e,user.UserName);
        return await Slice(events,page,30);
    }

    public async Task<int> Decide(ClaimsPrincipal actor, int id, int version, string action, string? note)
    {
        var user = Accounts.Id(actor);
        var admin = actor.IsInRole("Admin");
        await using var db = await factory.CreateDbContextAsync();
        var s = await db.Studios.SingleOrDefaultAsync(s => s.Id == id);
        if (s == null) return 404;
        if (action == "withdraw" ? s.OwnerId != user : !admin || s.OwnerId == user) return 403;
        if (s.Version != version) return 409;
        note = note?.Trim();
        if (note?.Length > 500 || (action is "return" or "remove" && string.IsNullOrWhiteSpace(note))) return 400;
        var next = (action, s.State) switch {
            ("approve","pending") => "published",
            ("return","pending") => "returned",
            ("remove","published") => "offline",
            ("withdraw","pending" or "published") => "offline",
            ("restore","offline") when s.IsSample && s.OwnerId == null => "published",
            _ => null
        };
        if (next == null) return 409;
        s.State = next;
        s.Visible = next == "published";
        s.Note = action is "return" or "remove" ? note : null;
        s.UpdatedAt = DateTime.UtcNow;
        if (s.Visible) s.PublishedAt = s.UpdatedAt;
        s.Version++;
        db.ReviewEvents.Add(new ReviewEvent { StudioId = id, ActorId = user, Action = action,
            Note = s.Note, Version = s.Version, At = s.UpdatedAt });
        // EF writes the state and audit together; Version rejects stale decisions.
        try { await db.SaveChangesAsync(); }
        catch (DbUpdateConcurrencyException) { return 409; }
        catch (DbUpdateException e) when (e.InnerException is Npgsql.PostgresException { SqlState: "23505" }) { return 409; }
        return 200;
    }
}
