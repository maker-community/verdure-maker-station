using Microsoft.EntityFrameworkCore;
using System.ComponentModel.DataAnnotations;
using NetTopologySuite.Geometries;

namespace Web;

public sealed partial class Studios(IDbContextFactory<StationDb> factory, Media.Covers covers, IConfiguration config, Localization.Labels labels)
{
    public async Task Initialize()
    {
        await using var db = await factory.CreateDbContextAsync();
        await db.Prepare();
        if (config.GetValue<bool>("Database:Initialize"))
        {
            // Add only missing keys. Preserve names, versions, owners and audit history.
            var names = await db.Studios.Where(s => s.CityKey == null).Select(s => s.City).Distinct().ToArrayAsync();
            if (names.Length > 0)
            {
                var keys = names.Select(name => labels.Cities.Resolve(name).Key).ToArray();
                await db.Database.ExecuteSqlAsync($"""
                    UPDATE "Studios" AS s SET "CityKey"=c.key
                    FROM unnest({names}::text[],{keys}::text[]) AS c(name,key)
                    WHERE s."CityKey" IS NULL AND s."City"=c.name
                    """);
            }
        }
        if (!config.GetValue<bool>("Database:SeedSamples")) return;
        await using var tx = await db.Database.BeginTransactionAsync();
        await db.Database.ExecuteSqlRawAsync("SELECT pg_advisory_xact_lock(74796214)");
        if (await db.Studios.AnyAsync()) return;
        void Add(string name, string city, int price, string tools, double lng, double lat) =>
            db.Add(new Studio { Name = name, City = city, CityKey = labels.Cities.Resolve(city).Key, Price = price, Tools = tools,
                Visible = true, State = "published", IsSample = true, Location = new Point(lng, lat) { SRID = 4326 } });
        Add("滨江电路实验室", "杭州", 25, "显微镜 · 热风枪 · 恒温焊台 · 可调电源",120.19,30.21);
        Add("张江原型工坊", "上海", 32, "3D 打印 · 烘料箱 · 游标卡尺",121.59,31.2);
        Add("南山信号工作室", "深圳", 38, "示波器 · 逻辑分析仪 · 信号源",113.93,22.53);
        Add("西溪微焊工坊", "杭州", 28, "回流焊 · 预热台 · 显微镜",120.07,30.27);
        Add("杨浦造物间", "上海", 18, "焊台 · 万用表 · 开发板",121.52,31.26);
        Add("福田模型社", "深圳", 30, "3D 打印 · 模型打磨 · 装配台",114.05,22.54);
        await db.SaveChangesAsync();
        await tx.CommitAsync();
    }

    internal static async Task<PageSet<T>> Slice<T>(IQueryable<T> rows, int page, int size = 18)
    {
        var count = await rows.CountAsync();
        var pages = Math.Max(1, (int)Math.Ceiling(count/(double)size));
        page = Math.Clamp(page, 1, pages);
        return new(await rows.Skip((page-1)*size).Take(size).ToListAsync(),count,page,pages);
    }

    public static string NormalizeCity(string? city)
    {
        var value = (city ?? "").Normalize(System.Text.NormalizationForm.FormKC).Trim();
        return value.Length >= 3 && value.EndsWith("市") ? value[..^1].TrimEnd() : value;
    }

    public async Task<PageSet<Studio>> Search(string? q, string? city, int page = 1,
        string? type = null, string? sort = null, int[]? saved = null, Guid? savedBy = null)
    {
        await using var db = await factory.CreateDbContextAsync();
        var rows = db.Studios.AsNoTracking().Where(s => s.Visible);
        var filter = labels.Cities.Filter(city);
        if (filter.Key.Length > 0)
            rows = rows.Where(s => s.CityKey == filter.Key || s.City == filter.Zh);
        if (!string.IsNullOrWhiteSpace(q))
        {
            var term = q.Trim().Replace("3D打印", "3D 打印").ToLowerInvariant();
            var alias = labels.SearchAlias(q)?.ToLowerInvariant();
            rows = rows.Where(s => s.Name.ToLower().Contains(term) || s.Tools.ToLower().Contains(term) || s.City.ToLower().Contains(term)
                || (s.Area != null && s.Area.ToLower().Contains(term))
                || (alias != null && (s.Name.ToLower().Contains(alias) || s.Tools.ToLower().Contains(alias)
                    || s.City.ToLower().Contains(alias) || (s.Area != null && s.Area.ToLower().Contains(alias)))));
        }
        if (savedBy != null) rows = rows.Where(s => db.SavedStudios.Any(f => f.UserId == savedBy && f.StudioId == s.Id));
        else if (saved is not null) rows = rows.Where(s => saved.Contains(s.Id));
        rows = type switch
        {
            "solder" => rows.Where(s => s.Tools.Contains("焊") || s.Tools.Contains("热风") || s.Tools.ToLower().Contains("solder")),
            "print" => rows.Where(s => s.Tools.Contains("打印") || s.Tools.ToLower().Contains("print")),
            "test" => rows.Where(s => s.Tools.Contains("示波") || s.Tools.Contains("分析仪") || s.Tools.Contains("万用表") || s.Tools.ToLower().Contains("oscilloscope")),
            "model" => rows.Where(s => s.Tools.Contains("模型") || s.Tools.Contains("打磨") || s.Tools.ToLower().Contains("model")),
            _ => rows
        };
        var ordered = sort switch
        {
            "low" => rows.OrderBy(s => s.Price).ThenBy(s => s.Id),
            "high" => rows.OrderByDescending(s => s.Price).ThenBy(s => s.Id),
            _ => rows.OrderBy(s => s.IsSample).ThenByDescending(s => s.PublishedAt ?? DateTime.UnixEpoch)
                     .ThenByDescending(s => s.Id)
        };
        return await Slice(ordered,page);
    }

    public async Task<Localization.CityEntry[]> Cities()
    {
        await using var db = await factory.CreateDbContextAsync();
        var names = await db.Studios.Where(s => s.Visible).Select(s => s.City).Distinct().ToArrayAsync();
        return names.Select(labels.Cities.Resolve).DistinctBy(c => c.Key)
            .OrderBy(c => c.Display(labels.English), StringComparer.CurrentCultureIgnoreCase).ToArray();
    }

    public async Task<Studio?> Find(int id)
    {
        await using var db = await factory.CreateDbContextAsync();
        return await db.Studios.AsNoTracking().SingleOrDefaultAsync(s => s.Visible && s.Id == id);
    }

    public async Task<Studio?> Editable(int id, Guid owner)
    {
        await using var db = await factory.CreateDbContextAsync();
        return await db.Studios.AsNoTracking().SingleOrDefaultAsync(s => s.Id == id && s.OwnerId == owner
            && (s.State == "returned" || s.State == "offline"));
    }

    public async Task Submit(Guid ownerId, Listing form, IFormFile? photo, CancellationToken ct, int? edit = null, int version = 0)
    {
        form.Name = form.Name.Trim();
        var city = labels.Cities.Resolve(form.City);
        form.City = city.Zh;
        form.Tools = form.Tools.Trim();
        form.Area = form.Area?.Trim();
        form.Contact = string.IsNullOrWhiteSpace(form.Contact) ? null : form.Contact.Trim();
        if (form.Contact?.Any(char.IsControl) == true)
            throw new ListingProblem("请使用单行联系方式，最多 120 个字符。");
        if (!Validator.TryValidateObject(form,new ValidationContext(form),null,true) ||
            form.City.Any(char.IsControl) || form.City.Contains("·") || form.City.Contains('/') ||
            form.Name.Any(char.IsControl))
            throw new ListingProblem("请检查场地名称、城市和设备信息。");
        await using var db = await factory.CreateDbContextAsync(ct);
        await using var tx = await db.Database.BeginTransactionAsync(ct);
        // Serialize submissions from one account, including simultaneous retries.
        await db.Database.ExecuteSqlAsync($"SELECT pg_advisory_xact_lock(hashtextextended({ownerId.ToString()},0))",ct);
        if (await db.Studios.AnyAsync(s => s.OwnerId == ownerId && s.Id != edit && s.Name == form.Name && (s.CityKey == city.Key || s.City == form.City),ct))
            throw new ListingProblem("同城同名场地已提交，请在个人中心管理原记录。");
        Studio studio;
        if (edit.HasValue)
        {
            studio = await db.Studios.SingleOrDefaultAsync(x => x.Id == edit && x.OwnerId == ownerId,ct)
                ?? throw new ListingProblem("场地不可编辑");
            if (studio.Version != version || studio.State is not ("returned" or "offline"))
                throw new ListingProblem("状态已更改，请刷新后重试。");
            studio.Version++;
        }
        else
        {
            studio = new Studio { OwnerId = ownerId };
            db.Studios.Add(studio);
        }
        studio.Name = form.Name;
        studio.City = form.City;
        studio.CityKey = city.Key;
        studio.Area = form.Area;
        studio.Contact = form.Contact;
        studio.ShareContact = form.Contact != null && form.ShareContact;
        studio.Tools = form.Tools;
        studio.Price = form.Price;
        studio.State = "pending";
        studio.SubmittedAt = studio.UpdatedAt = DateTime.UtcNow;
        studio.Note = null;
        if (photo is { Length: > 0 })
        {
            studio.PhotoKey = Guid.NewGuid();
            await covers.Save(studio.PhotoKey.Value,photo,ct);
        }
        try
        {
            await db.SaveChangesAsync(ct);
            db.ReviewEvents.Add(new ReviewEvent { StudioId = studio.Id, ActorId = ownerId,
                Action = edit.HasValue ? "resubmit" : "submit", Version = studio.Version, MailState = "queued" });
            await db.SaveChangesAsync(ct);
            await tx.CommitAsync(ct);
        }
        catch (DbUpdateConcurrencyException) { throw new ListingProblem("状态已更改，请刷新后重试。"); }
    }
}
