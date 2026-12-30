using System.ComponentModel.DataAnnotations;
using NetTopologySuite.Geometries;

namespace Web;

public class Listing
{
    [Required, StringLength(48)] public string Name { get; set; } = "";
    [Required, StringLength(16)] public string City { get; set; } = "";
    [Required, StringLength(200)] public string Tools { get; set; } = "";
    [StringLength(80)] public string? Area { get; set; }
    [StringLength(120)] public string? Contact { get; set; }
    public bool ShareContact { get; set; }
    [Range(0, 9999)] public int Price { get; set; } = 25;
}

public sealed class Studio : Listing
{
    public int Id { get; set; }
    public string? CityKey { get; set; }
    public Guid? OwnerId { get; set; }
    public bool Visible { get; set; }
    public string State { get; set; } = "pending";
    public int Version { get; set; } = 1;
    public DateTime SubmittedAt { get; set; } = DateTime.UtcNow;
    public DateTime? PublishedAt { get; set; }
    public DateTime UpdatedAt { get; set; } = DateTime.UtcNow;
    public string? Note { get; set; }
    public bool IsSample { get; set; }
    public Guid? PhotoKey { get; set; }
    public Point? Location { get; set; }
}

public sealed class ReviewEvent
{
    public long Id { get; set; }
    public int StudioId { get; set; }
    public Guid ActorId { get; set; }
    public required string Action { get; set; }
    public string? Note { get; set; }
    public int Version { get; set; }
    public DateTime At { get; set; } = DateTime.UtcNow;
    public string MailState { get; set; } = "none";
    public int Attempts { get; set; }
    public DateTime NextTry { get; set; } = DateTime.UtcNow;
}

public sealed record PageSet<T>(List<T> Items, int Total, int Page, int Pages)
{
    public static PageSet<T> Empty => new([],0,1,1);
}
public sealed record ReviewRow(Studio Space, string? Publisher);
public sealed record LogRow(ReviewEvent Event, string Actor);
public sealed record Desk(PageSet<ReviewRow> Rows, Dictionary<string,int> Counts, int Overdue, int Failed, int Waiting);
public sealed class ListingProblem(string message) : Exception(message);
