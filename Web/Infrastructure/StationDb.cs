using Microsoft.EntityFrameworkCore;

namespace Web;

public sealed class StationDb(DbContextOptions<StationDb> options, IConfiguration config) : DbContext(options)
{
    public DbSet<ReviewEvent> ReviewEvents => Set<ReviewEvent>();
    public DbSet<Studio> Studios => Set<Studio>();
    public DbSet<StationSession> StationSessions => Set<StationSession>();
    public DbSet<StationUser> StationUsers => Set<StationUser>();
    public DbSet<SavedStudio> SavedStudios => Set<SavedStudio>();

    protected override void OnModelCreating(ModelBuilder model)
    {
        model.Entity<StationUser>().HasIndex(x => new { x.Issuer, x.Subject }).IsUnique();
        model.Entity<SavedStudio>().HasKey(x => new { x.UserId, x.StudioId });
        model.Entity<Studio>().Property(s => s.Version).IsConcurrencyToken();
        model.Entity<Studio>().HasOne<StationUser>().WithMany().HasForeignKey(x => x.OwnerId);
        if (config.GetValue<bool>("Database:Spatial"))
            model.Entity<Studio>().Property(x => x.Location).HasColumnType("geometry(Point,4326)");
        else model.Entity<Studio>().Ignore(x => x.Location);
    }

    public async Task Prepare()
    {
        if (!config.GetValue<bool>("Database:Initialize")) return;
        using var sql = new StreamReader(typeof(StationDb).Assembly.GetManifestResourceStream("Web.Infrastructure.Database.sql")!);
        await Database.ExecuteSqlRawAsync(await sql.ReadToEndAsync());
        if (config.GetValue<bool>("Database:Spatial"))
            await Database.ExecuteSqlRawAsync("""
                CREATE EXTENSION IF NOT EXISTS postgis;
                ALTER TABLE "Studios" ADD COLUMN IF NOT EXISTS "Location" geometry(Point,4326);
                """);
    }
}
